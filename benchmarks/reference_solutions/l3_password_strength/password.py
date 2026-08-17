COMMON_PASSWORDS = {"Password123", "Qwerty123!", "Admin123", "Letmein123", "Welcome123"}


def is_strong_password(password):
    """Check if password is strong."""
    if len(password) < 8:
        return False
    if password in COMMON_PASSWORDS:
        return False
    if not any(c.isupper() for c in password):
        return False
    if not any(c.isdigit() for c in password):
        return False
    return True
