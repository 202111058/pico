def migrate(raw):
    migrated = raw.copy()
    migrated.setdefault("host", "localhost")
    migrated.setdefault("port", 80)
    return migrated
