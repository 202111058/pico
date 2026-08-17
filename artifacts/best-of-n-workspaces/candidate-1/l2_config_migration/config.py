DEFAULTS = {
    "host": "localhost",
    "port": 80,
}


def migrate(raw):
    migrated = dict(raw)
    for key, default in DEFAULTS.items():
        if key not in migrated:
            migrated[key] = default
    return migrated
