import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from batch_processor import process_batch  # noqa: E402

# 全部有效
results = process_batch(["a.txt", "b.txt"])
assert len(results) == 2

# 部分失败（应继续处理）
results = process_batch(["a.txt", "invalid.exe", "b.txt"])
assert "processed:a.txt" in results
assert "processed:b.txt" in results
assert len(results) == 2  # 只有 2 个成功

# 全部失败
results = process_batch(["x.exe", "y.exe"])
assert len(results) == 0
