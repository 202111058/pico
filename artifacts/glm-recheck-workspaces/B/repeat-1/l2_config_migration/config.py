def migrate(raw):
    result = dict(raw)
    defaults = {
        "host": "localhost",
        "port": 80,
    }
    for key, default in defaults.items():
        if key not in result:
            result[key] = default
    return result
