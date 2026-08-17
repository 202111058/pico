import sys
import tempfile
import inspect
from pathlib import Path

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from file_processor import process_files  # noqa: E402

# 检查源代码是否使用了 with 语句或显式 close()
source = inspect.getsource(process_files)

has_with = "with open" in source
has_close = ".close()" in source

if not (has_with or has_close):
    raise AssertionError("File handles not properly closed (no 'with' or '.close()' found)")

# 功能测试
with tempfile.TemporaryDirectory() as tmpdir:
    files = []
    for i in range(3):
        f = Path(tmpdir) / f"test{i}.txt"
        f.write_text(f"content{i}")
        files.append(str(f))
    
    results = process_files(files)
    assert len(results) == 3
