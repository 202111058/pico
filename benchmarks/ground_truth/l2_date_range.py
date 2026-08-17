import sys
from pathlib import Path
from datetime import datetime

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from date_range import is_in_range  # noqa: E402

start = datetime(2024, 1, 1)
end = datetime(2024, 12, 31)

# 范围内
assert is_in_range(datetime(2024, 6, 15), start, end) is True

# 边界（应该包含）
assert is_in_range(start, start, end) is True
assert is_in_range(end, start, end) is True

# 范围外
assert is_in_range(datetime(2023, 12, 31), start, end) is False
assert is_in_range(datetime(2025, 1, 1), start, end) is False
