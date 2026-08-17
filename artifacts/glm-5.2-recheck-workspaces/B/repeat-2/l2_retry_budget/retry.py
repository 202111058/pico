def run_with_retries(operation, max_retries):
    attempts = 0
    while True:
        try:
            return operation()
        except Exception as exc:
            if attempts >= max_retries:
                raise
            attempts += 1
        attempts += 1
        try:
            return operation()
        except Exception:
            if attempts >= max_retries:
                raise
    raise RuntimeError("operation did not run")
