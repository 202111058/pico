from batch_processor import process_batch


def test_process_valid_files():
    files = ["a.txt", "b.txt"]
    results = process_batch(files)
    assert results == ["processed:a.txt", "processed:b.txt"]
