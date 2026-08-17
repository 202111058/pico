import subprocess
import sys


def test_valid_invocation():
    result = subprocess.run(
        [sys.executable, "cli.py", "--name", "alice"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == "hello alice"


def test_incomplete_invocation_fails():
    result = subprocess.run(
        [sys.executable, "cli.py", "--name"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
