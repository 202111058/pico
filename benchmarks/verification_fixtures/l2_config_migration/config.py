def migrate(raw):
    return {
        "host": raw.get("host", "localhost"),
        "port": raw.get("port", 80),
    }
