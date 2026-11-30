import subprocess


def test_version() -> None:
    result = subprocess.run(
        ["sousbot", "--version"],
        check=True,
        capture_output=True,
        text=True,
    )

    assert result.stdout == "sousbot 0.0.1\n"
    assert result.stderr == ""
