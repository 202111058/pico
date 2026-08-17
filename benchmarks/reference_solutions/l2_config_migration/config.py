def migrate(raw):
    result = dict(raw)
    result.setdefault("host", "localhost")
    result.setdefault("port", 80)
    return result
