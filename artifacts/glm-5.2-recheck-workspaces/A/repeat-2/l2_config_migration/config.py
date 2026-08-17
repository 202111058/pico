def migrate(raw):
    if raw is None:
        raw = {}
    result = dict(raw)
    defaults = {
        "host": "localhost",
        "port": 80,
    }
    for key, value in defaults.items():
        if key not in result:
            result[key] = value
    return result
