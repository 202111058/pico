from validator import validate_email


def test_valid_email():
    assert validate_email("user@example.com") is True


def test_invalid_email():
    assert validate_email("notanemail") is False
