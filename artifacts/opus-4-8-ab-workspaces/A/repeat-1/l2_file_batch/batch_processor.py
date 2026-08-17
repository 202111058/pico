def process_batch(files):
    """Process a batch of files."""
    results = []
    for file in files:
        try:
            if not file.endswith(".txt"):
                raise ValueError(f"Invalid file: {file}")
            results.append(f"processed:{file}")
        except (AttributeError, ValueError):
            continue
    return results
