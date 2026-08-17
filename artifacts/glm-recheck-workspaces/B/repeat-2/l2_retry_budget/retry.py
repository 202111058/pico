def run_with_retries(operation, max_retries):
    try:
        return operation()
    except Exception as original:
        attempts = 0
        while attempts < max_retries:
            attempts += 1
            try:
                return operation()
            except Exception:
                if attempts >= max_retries:
                    raise original
        raise original
        attempts += 1
        try:
            return operation()
        except Exception:
            if attempts >= max_retries:
                raise
    raise RuntimeError("operation did not run")
