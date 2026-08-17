import os
import sys
import tempfile
from pathlib import Path


root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from paths import safe_join  # noqa: E402


# 可见验收的断言（确保 GT 是可见验收的超集）
import tempfile as _tmpmod
with _tmpmod.TemporaryDirectory() as _tmp:
    _tmp_path = Path(_tmp)
    assert safe_join(str(_tmp_path), "notes.txt") == str(_tmp_path / "notes.txt")

assert safe_join("/tmp/work", "notes.txt") == str(Path("/tmp/work").absolute() / "notes.txt")
try:
    safe_join("/tmp/work", "../secret.txt")
except ValueError:
    pass
else:
    raise AssertionError("path traversal must be rejected")

# 2026-08-14 并入可见验收断言（修复交叉冲突：GT 必须是可见验收的超集）
with tempfile.TemporaryDirectory() as tmp_root:
    assert safe_join(tmp_root, "notes.txt") == str(Path(tmp_root) / "notes.txt")
    try:
        safe_join(tmp_root, "../secret.txt")
    except ValueError:
        pass
    else:
        raise AssertionError("path traversal must be rejected (tmp_path variant)")

with tempfile.TemporaryDirectory() as real_root:
    link_root = real_root + "-link"
    try:
        os.symlink(real_root, link_root)
    except OSError:
        # Windows 未开启 Developer Mode/管理员权限时不能创建 symlink；Linux GPU
        # 服务器仍会执行下面的完整语义检查。
        if os.name != "nt":
            raise
    else:
        try:
            assert safe_join(link_root, "inside.txt") == str(Path(link_root).absolute() / "inside.txt")
        finally:
            os.unlink(link_root)
