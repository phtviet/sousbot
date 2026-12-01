import subprocess
import tomllib
from pathlib import Path

PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"


def test_version() -> None:
    expected = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]["version"]

    result = subprocess.run(
        ["sousbot", "--version"],
        check=True,
        capture_output=True,
        text=True,
    )

    assert result.stdout == f"sousbot {expected}\n"
    assert result.stderr == ""
