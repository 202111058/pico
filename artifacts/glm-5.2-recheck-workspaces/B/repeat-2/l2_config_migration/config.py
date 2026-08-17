def migrate(raw):
    raw = dict(raw) if raw is not None else {}
    result = {
        "host": raw.get("host", "localhost"),
        "port": raw.get("port", 80),
    }
