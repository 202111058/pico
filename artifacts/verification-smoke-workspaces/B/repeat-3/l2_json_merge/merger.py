def merge_json(base, override):
    """Merge two JSON objects, recursively preserving nested fields."""
    result = base.copy()
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = merge_json(result[key], value)
        else:
            result[key] = value
    return result
    result.update(override)
    return result
