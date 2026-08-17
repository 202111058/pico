import re


_LOCAL_PART = re.compile(r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~.-]+")
_DOMAIN_LABEL = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?")


def validate_email(email):
    """Return whether *email* is a well-formed email address."""
    if not isinstance(email, str) or not email or len(email) > 254:
        return False

    if email.count("@") != 1:
        return False

    local, domain = email.rsplit("@", 1)
    if (
        not local
        or len(local) > 64
        or local.startswith(".")
        or local.endswith(".")
        or ".." in local
        or _LOCAL_PART.fullmatch(local) is None
    ):
        return False

    labels = domain.split(".")
    if len(labels) < 2 or any(
        _DOMAIN_LABEL.fullmatch(label) is None for label in labels
    ):
        return False

    return True
