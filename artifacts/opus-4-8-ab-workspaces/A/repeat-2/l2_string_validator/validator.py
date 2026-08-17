import re


_EMAIL_PATTERN = re.compile(
    r"^[A-Za-z0-9!#$%&amp;'*+/=?^_`{|}~-]+"
    r"(?:\.[A-Za-z0-9!#$%&amp;'*+/=?^_`{|}~-]+)*"
    r"@"
    r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+"
    r"[A-Za-z]{2,63}$"
)


def validate_email(email):
    """Return whether *email* is a syntactically valid email address."""
    if not isinstance(email, str) or not email:
        return False
    if len(email) &gt; 254:
        return False
    return _EMAIL_PATTERN.fullmatch(email) is not None
