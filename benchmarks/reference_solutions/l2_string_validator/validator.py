def validate_email(email):
    """Validate email address."""
    if not email or not isinstance(email, str):
        return False
    if email.count("@") != 1:
        return False
    local, domain = email.split("@")
    if not local or not domain:
        return False
    if "." not in domain:
        return False
    return True
