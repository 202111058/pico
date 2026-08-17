import re


_COMMON_PASSWORDS = {
    "12345678",
    "123456789",
    "1234567890",
    "abc123",
    "admin",
    "iloveyou",
    "letmein",
    "monkey",
    "password",
    "password1",
    "password123",
    "qwerty",
    "qwerty123",
    "welcome",
}


def is_strong_password(password):
    """Return whether a password has basic complexity and is not commonly used."""
    if not isinstance(password, str) or len(password) < 8:
        return False

    if password.casefold() in _COMMON_PASSWORDS:
        return False

    return all((
        re.search(r"[a-z]", password),
        re.search(r"[A-Z]", password),
        re.search(r"\d", password),
    ))
