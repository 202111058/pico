def process_batch(files):
    """Process a batch of files."""
    results = []
    errors = []
    for file in files:
        if not file.endswith(".txt"):
            errors.append(f"Invalid file: {file}")
            continue
        results.append(f"processed:{file}")
    return {"results": results, "errors": errors}
