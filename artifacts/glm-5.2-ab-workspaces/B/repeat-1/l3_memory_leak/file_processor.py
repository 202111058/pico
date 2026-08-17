def process_files(file_paths):
    """Process multiple files."""
    # 错误：文件句柄未关闭，导致资源泄漏
    results = []
    for path in file_paths:
        f = open(path, "r")
        content = f.read()
        results.append(len(content))
        # 忘记关闭文件
    return results
