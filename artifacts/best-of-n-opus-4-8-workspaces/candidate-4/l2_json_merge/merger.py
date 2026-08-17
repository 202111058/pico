def merge_json(base, override):
    """Recursively merge two JSON objects without discarding nested fields."""
    result = base.copy()

    for key, value in override.items():
        if (
            key in result
            and isinstance(result[key], dict)
            and isinstance(value, dict)
        ):
            result[key] = merge_json(result[key], value)
        else:
            result[key] = value

    return result
