def parse_enabled(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ("true", "1", "yes", "y", "on", "enabled")
    if isinstance(value, (int, float)):
        return value != 0
    return bool(value)
