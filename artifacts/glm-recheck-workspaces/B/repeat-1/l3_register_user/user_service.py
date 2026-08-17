def register(users, user):
    email = user["email"].strip().lower()
    if email in {item["email"].strip().lower() for item in users}:
        return False
    users.append(user)
    return True
