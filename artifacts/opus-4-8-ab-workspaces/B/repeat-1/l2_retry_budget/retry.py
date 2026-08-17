def run_with_retries(operation, max_retries):
    retries = 0
    while True:
        try:
            return operation()
        except Exception:
            if retries >= max_retries:
                raise
            retries += 1
