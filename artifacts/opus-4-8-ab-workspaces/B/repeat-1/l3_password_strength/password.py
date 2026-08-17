COMMON_WEAK_PASSWORDS = {
    "12345678",
    "123456789",
    "password",
    "password1",
    "password123",
    "qwerty123",
    "letmein",
    "welcome",
    "admin123",
}


def is_strong_password(password):
    """Return whether a password has sufficient complexity and is not common."""
    if not isinstance(password, str) or len(password) &lt; 8:
        return False

    if password.casefold() in COMMON_WEAK_PASSWORDS:
        return False

    return (
        any(char.islower() for char in password)
        and any(char.isupper() for char in password)
        and any(char.isdigit() for char in password)
    )
