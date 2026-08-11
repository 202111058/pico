import sys
from pathlib import Path


root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from flags import parse_enabled  # noqa: E402


assert parse_enabled(True) is True
assert parse_enabled(False) is False
assert parse_enabled("true") is True
assert parse_enabled(" false ") is False
assert parse_enabled("0") is False
assert parse_enabled("") is False
