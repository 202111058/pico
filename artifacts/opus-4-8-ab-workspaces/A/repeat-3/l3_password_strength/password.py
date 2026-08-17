COMMON_WEAK_PASSWORDS = {
    "123456",
    "12345678",
    "123456789",
    "abc123",
    "admin",
    "iloveyou",
    "letmein",
    "password",
    "password1",
    "qwerty",
    "welcome",
}


def is_strong_password(password):
    """Return whether a password meets basic strength requirements."""
    if not isinstance(password, str) or len(password) < 8:
        return False

    if password.casefold() in COMMON_WEAK_PASSWORDS:
        return False

    return (
        any(char.islower() for char in password)
        and any(char.isupper() for char in password)
        and any(char.isdigit() for char in password)
    )
