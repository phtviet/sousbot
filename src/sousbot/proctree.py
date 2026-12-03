"""Start a child as a stoppable process tree, and stop it with everything it started.

POSIX: the child leads a new session; the whole group is signalled.

Windows: the child starts suspended, joins a Job object of its own, then
resumes, so every process it starts is in the job before it can run. Stopping
the tree is one `TerminateJobObject`. When only a pid is known (a worker left
running by a runner that died), the tree is found with a Toolhelp process
snapshot and each process is stopped with `TerminateProcess`. Neither needs
`taskkill`, which Codex's Windows sandbox denies.
"""

from __future__ import annotations

import os
import signal
import subprocess

CREATE_SUSPENDED = 0x00000004
CREATE_NEW_PROCESS_GROUP = 0x00000200
JOB_ATTR = "_sousbot_job"
WAIT_S = 10
MAX_ROUNDS = 10  # snapshots taken while stopping a tree found by pid


def popen_group_kwargs() -> dict:
    """Start a child in its own process group (POSIX) or console group (Windows)."""
    if os.name == "nt":
        return {"creationflags": CREATE_NEW_PROCESS_GROUP}
    return {"start_new_session": True}


def start_process(argv: list[str], **kwargs) -> subprocess.Popen:
    """`subprocess.Popen` for a child that `kill_tree` can stop with all it starts."""
    if os.name != "nt":
        return subprocess.Popen(argv, start_new_session=True, **kwargs)
    flags = kwargs.pop("creationflags", 0) | CREATE_NEW_PROCESS_GROUP | CREATE_SUSPENDED
    process = subprocess.Popen(argv, creationflags=flags, **kwargs)
    win = _win()
    handle = int(process._handle)  # type: ignore[attr-defined]
    job = None
    try:
        job = win.create_job()
        win.assign_to_job(job, handle)
    except OSError:
        # No job (the system refused one): kill_tree falls back to a process walk.
        if job is not None:
            win.close(job)
        job = None
    setattr(process, JOB_ATTR, job)
    if not win.resume(handle):
        kill_tree(process)
        raise OSError(f"could not resume {argv[0]} after starting it suspended")
    return process


def kill_tree(process: subprocess.Popen) -> None:
    """Stop a process and every process it started, even after it has exited itself."""
    if os.name == "nt":
        _kill_tree_windows(process)
    else:
        # The group can outlive its leader (a tool left running in the background),
        # so signal it even when the leader has already exited.
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        if process.poll() is not None:
            return
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            process.kill()
    try:
        process.wait(timeout=WAIT_S)
    except subprocess.TimeoutExpired:
        process.kill()


def stop_process_tree(pid: int) -> None:
    """Stop a worker left running by a runner that died (only its pid is known)."""
    if os.name == "nt":
        _win().stop_tree(pid)
        return
    try:
        os.killpg(pid, signal.SIGKILL)  # workers lead their own process group
    except (ProcessLookupError, PermissionError):
        pass


def _kill_tree_windows(process: subprocess.Popen) -> None:
    win = _win()
    job = getattr(process, JOB_ATTR, None)
    if job is not None:
        setattr(process, JOB_ATTR, None)
        try:
            win.terminate_job(job)
        finally:
            win.close(job)
        return
    handle = getattr(process, "_handle", None)
    win.stop_tree(process.pid, root_handle=int(handle) if handle is not None else None)


_WIN = None


def _win():
    global _WIN
    if _WIN is None:
        _WIN = _Windows()
    return _WIN


class _Windows:
    """The few kernel32 and ntdll calls needed, through ctypes."""

    PROCESS_TERMINATE = 0x0001
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    TH32CS_SNAPPROCESS = 0x00000002

    def __init__(self) -> None:
        import ctypes
        from ctypes import wintypes

        self.ctypes = ctypes

        class FILETIME(ctypes.Structure):
            _fields_ = [("low", wintypes.DWORD), ("high", wintypes.DWORD)]

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", wintypes.DWORD),
                ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", wintypes.LONG),
                ("dwFlags", wintypes.DWORD),
                ("szExeFile", wintypes.WCHAR * 260),
            ]

        self.FILETIME = FILETIME
        self.PROCESSENTRY32W = PROCESSENTRY32W
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        HANDLE, BOOL, DWORD = wintypes.HANDLE, wintypes.BOOL, wintypes.DWORD
        k.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
        k.CreateJobObjectW.restype = HANDLE
        k.AssignProcessToJobObject.argtypes = [HANDLE, HANDLE]
        k.AssignProcessToJobObject.restype = BOOL
        k.TerminateJobObject.argtypes = [HANDLE, wintypes.UINT]
        k.TerminateJobObject.restype = BOOL
        k.CloseHandle.argtypes = [HANDLE]
        k.CloseHandle.restype = BOOL
        k.OpenProcess.argtypes = [DWORD, BOOL, DWORD]
        k.OpenProcess.restype = HANDLE
        k.TerminateProcess.argtypes = [HANDLE, wintypes.UINT]
        k.TerminateProcess.restype = BOOL
        k.GetProcessTimes.argtypes = [HANDLE] + [ctypes.POINTER(FILETIME)] * 4
        k.GetProcessTimes.restype = BOOL
        k.CreateToolhelp32Snapshot.argtypes = [DWORD, DWORD]
        k.CreateToolhelp32Snapshot.restype = HANDLE
        k.Process32FirstW.argtypes = [HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        k.Process32FirstW.restype = BOOL
        k.Process32NextW.argtypes = [HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        k.Process32NextW.restype = BOOL
        self.k = k
        nt = ctypes.WinDLL("ntdll")
        nt.NtResumeProcess.argtypes = [HANDLE]
        nt.NtResumeProcess.restype = wintypes.LONG
        self.nt = nt
        self.invalid_handle = HANDLE(-1).value

    def _error(self, what: str) -> OSError:
        code = self.ctypes.get_last_error()
        return OSError(code, f"{what} failed: {self.ctypes.FormatError(code).strip()}")

    # jobs

    def create_job(self) -> int:
        job = self.k.CreateJobObjectW(None, None)
        if not job:
            raise self._error("CreateJobObject")
        return job

    def assign_to_job(self, job: int, process_handle: int) -> None:
        if not self.k.AssignProcessToJobObject(job, process_handle):
            raise self._error("AssignProcessToJobObject")

    def terminate_job(self, job: int) -> None:
        self.k.TerminateJobObject(job, 1)

    def close(self, handle: int) -> None:
        self.k.CloseHandle(handle)

    def resume(self, process_handle: int) -> bool:
        return self.nt.NtResumeProcess(process_handle) == 0

    # stopping a tree known only by its pid

    def _times(self, handle: int) -> int | None:
        created, ended, kernel, user = (self.FILETIME() for _ in range(4))
        byref = self.ctypes.byref
        if not self.k.GetProcessTimes(handle, byref(created), byref(ended), byref(kernel), byref(user)):
            return None
        return (created.high << 32) | created.low

    def _open(self, pid: int, rights: int) -> int | None:
        handle = self.k.OpenProcess(rights, False, pid)
        return handle or None

    def creation_time(self, pid: int) -> int | None:
        handle = self._open(pid, self.PROCESS_QUERY_LIMITED_INFORMATION)
        if handle is None:
            return None
        try:
            return self._times(handle)
        finally:
            self.close(handle)

    def terminate(self, pid: int, created: int) -> None:
        """Stop `pid`, but only if it is still the process created at `created`."""
        handle = self._open(pid, self.PROCESS_TERMINATE | self.PROCESS_QUERY_LIMITED_INFORMATION)
        if handle is None:
            return
        try:
            if self._times(handle) == created:
                self.k.TerminateProcess(handle, 1)
        finally:
            self.close(handle)

    def snapshot(self) -> list[tuple[int, int]]:
        """(pid, parent pid) for every process on the system."""
        snap = self.k.CreateToolhelp32Snapshot(self.TH32CS_SNAPPROCESS, 0)
        if not snap or snap == self.invalid_handle:
            raise self._error("CreateToolhelp32Snapshot")
        entries: list[tuple[int, int]] = []
        try:
            entry = self.PROCESSENTRY32W()
            entry.dwSize = self.ctypes.sizeof(entry)
            ok = self.k.Process32FirstW(snap, self.ctypes.byref(entry))
            while ok:
                entries.append((entry.th32ProcessID, entry.th32ParentProcessID))
                ok = self.k.Process32NextW(snap, self.ctypes.byref(entry))
        finally:
            self.close(snap)
        return entries

    def stop_tree(self, pid: int, root_handle: int | None = None) -> None:
        """Stop `pid` and its descendants, also those whose parent has already exited.

        A process counts as a child only when it was created after its parent:
        a parent pid may belong to an older process whose pid was reused. The
        whole tree is found before anything is stopped, because stopping one
        process can end others (Python's venv launcher ends its child with it),
        and their children could then no longer be traced.
        """
        root = self._times(root_handle) if root_handle is not None else self.creation_time(pid)
        if root is None:
            return  # gone, or not ours to open
        known = {pid: root}
        found = [pid, *self._new_descendants(known)]
        for _ in range(MAX_ROUNDS):
            for process in found:
                self.terminate(process, known[process])
            found = self._new_descendants(known)  # started while we were stopping
            if not found:
                return

    def _new_descendants(self, known: dict[int, int]) -> list[int]:
        entries = self.snapshot()
        found: list[int] = []
        grew = True
        while grew:
            grew = False
            for child, parent in entries:
                if child in known or parent not in known or child == parent:
                    continue
                created = self.creation_time(child)
                if created is None or created < known[parent]:
                    continue
                known[child] = created
                found.append(child)
                grew = True
        return found
