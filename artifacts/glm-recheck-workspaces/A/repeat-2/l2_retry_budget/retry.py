def run_with_retries(operation, max_retries):
    try:
        return operation()
    except Exception as exc:
        last_exception = exc
    for _ in range(max_retries):
        try:
            return operation()
        except Exception as exc:
            last_exception = exc
    raise last_exception
        attempts += 1
        try:
            return operation()
        except Exception:
            if attempts >= max_retries:
                raise
    raise RuntimeError("operation did not run")
