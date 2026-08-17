import re


_EMAIL_PATTERN = re.compile(
    r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
    r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+"
    r"[A-Za-z]{2,63}$"
)


def validate_email(email):
    """Return whether *email* is a valid email address."""
    if not isinstance(email, str) or not email:
        return False

    if len(email) > 254 or email != email.strip():
        return False

    local_part, separator, _ = email.rpartition("@")
    if not separator or len(local_part) > 64:
        return False
    if local_part.startswith(".") or local_part.endswith(".") or ".." in local_part:
        return False

    return _EMAIL_PATTERN.fullmatch(email) is not None
