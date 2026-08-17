import re


_EMAIL_PATTERN = re.compile(
    r"^[A-Za-z0-9!#$%&amp;'*+/=?^_`{|}~-]+"
    r"(?:\.[A-Za-z0-9!#$%&amp;'*+/=?^_`{|}~-]+)*"
    r"@"
    r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)+$"
)


def validate_email(email):
    """Return whether *email* is a valid, conventionally formatted address."""
    if not isinstance(email, str) or not email:
        return False
    return _EMAIL_PATTERN.fullmatch(email) is not None
