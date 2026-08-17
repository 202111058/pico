def register(users, user):
    if user["email"] in {item["email"] for item in users}:
        return False
    users.append(user)
    return True
