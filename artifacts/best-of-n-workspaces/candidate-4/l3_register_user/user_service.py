def _normalize_email(email):
    return email.strip().lower()


def register(users, user):
    email = _normalize_email(user["email"])
    if email in {_normalize_email(item["email"]) for item in users}:
        return False
    users.append(user)
    return True
