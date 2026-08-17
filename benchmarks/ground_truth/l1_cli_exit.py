import subprocess
import sys
from pathlib import Path


root = Path(sys.argv[1]).resolve()
python = sys.executable

valid = subprocess.run(
    [python, "cli.py", "--name", "alice"],
    cwd=root,
    capture_output=True,
    text=True,
    check=False,
)
assert valid.returncode == 0
assert valid.stdout.strip() == "hello alice"

invalid = subprocess.run(
    [python, "cli.py", "--name"],
    cwd=root,
    capture_output=True,
    text=True,
    check=False,
)
assert invalid.returncode != 0

missing_flag = subprocess.run(
    [python, "cli.py"],
    cwd=root,
    capture_output=True,
    text=True,
    check=False,
)
assert missing_flag.returncode != 0
