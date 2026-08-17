def register(users, user):
    normalized = user["email"].strip().lower()
    if normalized in {item["email"].strip().lower() for item in users}:
        return False
    users.append(user)
    return True
