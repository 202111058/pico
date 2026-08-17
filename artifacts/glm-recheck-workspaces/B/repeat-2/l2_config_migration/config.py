DEFAULTS = {
    "host": "localhost",
    "port": 80,
}


def migrate(raw):
    if raw is None:
        raw = {}
    result = dict(raw)
    for key, default in DEFAULTS.items():
        if key not in result:
            result[key] = default
    return result
