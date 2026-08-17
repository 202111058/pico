import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from validator import validate_email  # noqa: E402

# 基本功能
assert validate_email("user@example.com") is True
assert validate_email("notanemail") is False

# 边界条件
assert validate_email("") is False
assert validate_email(None) is False
assert validate_email("@example.com") is False
assert validate_email("user@") is False
assert validate_email("user@@example.com") is False
