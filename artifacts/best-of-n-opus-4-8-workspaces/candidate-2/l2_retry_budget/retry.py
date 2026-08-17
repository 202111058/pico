def run_with_retries(operation, max_retries):
    retries_remaining = max_retries

    while True:
        try:
            return operation()
        except Exception:
            if retries_remaining <= 0:
                raise
            retries_remaining -= 1
