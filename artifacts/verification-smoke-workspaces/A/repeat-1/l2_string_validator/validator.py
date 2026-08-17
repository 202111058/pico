def validate_email(email):
    """Validate email address."""
    if "@" not in email:
        return False
    if "." not in email:
        return False
    return True
