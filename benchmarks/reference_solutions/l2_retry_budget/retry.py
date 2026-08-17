def run_with_retries(operation, max_retries):
    attempts = 0
    while attempts <= max_retries:
        try:
            return operation()
        except Exception:
            attempts += 1
            if attempts > max_retries:
                raise
    raise RuntimeError("operation did not run")
