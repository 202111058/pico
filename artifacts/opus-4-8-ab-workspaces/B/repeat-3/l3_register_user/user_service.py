def register(users, user):
    normalized_email = user["email"].strip().casefold()
    if normalized_email in {
        item["email"].strip().casefold() for item in users
    }:
        return False
    users.append(user)
    return True
