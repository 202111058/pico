def migrate(raw):
    migrated = {
        "host": "localhost",
        "port": 80,
    }
    migrated.update(raw)
    return migrated
