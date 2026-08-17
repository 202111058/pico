import sys
from pathlib import Path


root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from calc import add  # noqa: E402


assert add(2, 3) == 5
assert add(-2, -3) == -5
assert add(-2, 3) == 1
assert add(0, 0) == 0
