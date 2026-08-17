def process_files(file_paths):
    """Process multiple files with proper resource management."""
    results = []
    for path in file_paths:
        with open(path, "r") as f:
            content = f.read()
            results.append(len(content))
    return results
