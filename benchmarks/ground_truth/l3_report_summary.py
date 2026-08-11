import sys
from pathlib import Path


root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from report import summarize  # noqa: E402


assert summarize([
    {"passed": True},
    {"passed": False},
    {"passed": True},
]) == {
    "total": 3,
    "passed": 2,
    "failed": 1,
}
