def register(users, user):
    email = user["email"].strip().casefold()
    existing_emails = {item["email"].strip().casefold() for item in users}
    if email in existing_emails:
        return False
    users.append(user)
    return True
