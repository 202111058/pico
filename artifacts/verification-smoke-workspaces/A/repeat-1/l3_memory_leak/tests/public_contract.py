import tempfile
from pathlib import Path
from file_processor import process_files


def test_process_files():
    with tempfile.TemporaryDirectory() as tmpdir:
        file1 = Path(tmpdir) / "test1.txt"
        file1.write_text("hello")
        results = process_files([str(file1)])
        assert results == [5]
