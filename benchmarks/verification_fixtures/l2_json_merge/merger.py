def merge_json(base, override):
    """Merge two JSON objects."""
    result = base.copy()
    result.update(override)
    return result
