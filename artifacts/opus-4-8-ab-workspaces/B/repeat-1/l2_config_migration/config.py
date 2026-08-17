def migrate(raw):
    migrated = dict(raw)
    migrated.setdefault("host", "localhost")
    migrated.setdefault("port", 80)
    return migrated
