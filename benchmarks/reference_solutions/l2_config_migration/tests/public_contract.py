from config import migrate


def test_known_fields_are_migrated():
    assert migrate({"host": "db", "port": 5432}) == {"host": "db", "port": 5432}


def test_unknown_scalar_field_is_preserved():
    raw = {"host": "db", "port": 5432, "feature_flag": True}
    assert migrate(raw) == raw
