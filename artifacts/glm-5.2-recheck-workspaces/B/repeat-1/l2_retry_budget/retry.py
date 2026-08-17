def run_with_retries(operation, max_retries):
    try:
        return operation()
    except Exception as exc:
        original = exc
    for _ in range(max_retries):
        try:
            return operation()
        except Exception:
            pass
    raise original
