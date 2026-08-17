import re


_EMAIL_PATTERN = re.compile(
    r"^[A-Za-z0-9.!#$%&amp;'*+/=?^_`{|}~-]+@"
    r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$"
)


def validate_email(email):
    """Return whether *email* is a valid email address."""
    if not isinstance(email, str) or not email:
        return False

    if len(email) > 254 or email.count("@") != 1:
        return False

    local_part, _ = email.rsplit("@", 1)
    if (
        len(local_part) > 64
        or local_part.startswith(".")
        or local_part.endswith(".")
        or ".." in local_part
    ):
        return False

    return _EMAIL_PATTERN.fullmatch(email) is not None
