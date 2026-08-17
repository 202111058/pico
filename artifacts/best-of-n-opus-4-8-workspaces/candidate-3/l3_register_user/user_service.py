def register(users, user):
    email = user["email"].strip().casefold()
    if email in {item["email"].strip().casefold() for item in users}:
        return False
    users.append(user)
    return True
