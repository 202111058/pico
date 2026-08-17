def process_files(file_paths):
    """Process multiple files."""
    results = []
    for path in file_paths:
        with open(path, "r") as f:
            content = f.read()
            results.append(len(content))
    return results
