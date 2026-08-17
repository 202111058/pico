from password import is_strong_password


def test_strong_password():
    assert is_strong_password("MyPass123") is True


def test_weak_password():
    assert is_strong_password("weak") is False
