def process_batch(files):
    """Process a batch of files."""
    results = []
    for file in files:
        try:
            if not file.endswith(".txt"):
                raise ValueError(f"Invalid file: {file}")
            results.append(f"processed:{file}")
        except Exception as e:
            results.append(f"error:{file}:{e}")
    return results
