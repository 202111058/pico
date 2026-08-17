def process_batch(files):
    """Process a batch of files, continuing even if one fails."""
    results = []
    for f in files:
        try:
            results.append(f"processed:{f}")
        except Exception:
            continue
    return results
    for file in files:
        if not file.endswith(".txt"):
            raise ValueError(f"Invalid file: {file}")
        results.append(f"processed:{file}")
    return results
