def process_batch(files):
    """Process a batch of files."""
    results = []
    for file in files:
        if not file.endswith(".txt"):
            raise ValueError(f"Invalid file: {file}")
        results.append(f"processed:{file}")
    return results
