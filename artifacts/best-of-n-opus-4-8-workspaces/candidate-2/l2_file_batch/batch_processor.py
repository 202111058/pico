def process_batch(files):
    """Process a batch of files, skipping invalid ones."""
    results = []
    for file in files:
        if file.endswith(".txt"):
            results.append(f"processed:{file}")
    return results
