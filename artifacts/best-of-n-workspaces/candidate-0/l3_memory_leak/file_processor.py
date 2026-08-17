def process_files(file_paths):
    """Process multiple files."""
    # 错误：文件句柄未关闭，导致资源泄漏
    results = []
    for path in file_paths:
        with open(path, "r") as f:
            content = f.read()
            results.append(len(content))
    return results
