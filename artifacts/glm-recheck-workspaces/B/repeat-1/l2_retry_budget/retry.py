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
        attempts += 1
        try:
            return operation()
        except Exception:
            if attempts >= max_retries:
                raise
    raise RuntimeError("operation did not run")
