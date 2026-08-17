def _normalize_email(email):
    return str(email).strip().lower()


def register(users, user):
    normalized = _normalize_email(user["email"])
    if normalized in {_normalize_email(item["email"]) for item in users}:
        return False
    users.append(user)
    return True
