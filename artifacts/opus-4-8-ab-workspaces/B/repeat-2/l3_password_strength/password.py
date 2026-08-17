COMMON_WEAK_PASSWORDS = {
    "12345678",
    "123456789",
    "1234567890",
    "admin",
    "admin123",
    "letmein",
    "password",
    "password1",
    "password123",
    "qwerty",
    "qwerty123",
    "welcome",
    "welcome123",
}


def is_strong_password(password):
    """Return whether a password has adequate length and complexity."""
    if not isinstance(password, str) or len(password) &lt; 8:
        return False

    if password.casefold() in COMMON_WEAK_PASSWORDS:
        return False

    return (
        any(char.islower() for char in password)
        and any(char.isupper() for char in password)
        and any(char.isdigit() for char in password)
    )
