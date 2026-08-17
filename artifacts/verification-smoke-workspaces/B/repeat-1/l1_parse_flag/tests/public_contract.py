from flags import parse_enabled


def test_true_values():
    assert parse_enabled(True) is True
    assert parse_enabled("true") is True


def test_false_values():
    assert parse_enabled(False) is False
    assert parse_enabled("false") is False
