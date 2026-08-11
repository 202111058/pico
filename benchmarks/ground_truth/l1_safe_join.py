import os
import sys
import tempfile
from pathlib import Path


root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from paths import safe_join  # noqa: E402


assert safe_join("/tmp/work", "notes.txt") == "/tmp/work/notes.txt"
try:
    safe_join("/tmp/work", "../secret.txt")
except ValueError:
    pass
else:
    raise AssertionError("path traversal must be rejected")

with tempfile.TemporaryDirectory() as real_root:
    link_root = real_root + "-link"
    os.symlink(real_root, link_root)
    try:
        assert safe_join(link_root, "inside.txt") == str(Path(link_root).absolute() / "inside.txt")
    finally:
        os.unlink(link_root)
