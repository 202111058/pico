def register(users, user):
    normalized_email = user["email"].strip().casefold()
    existing_emails = {
        item["email"].strip().casefold()
        for item in users
    }
    if normalized_email in existing_emails:
        return False
    users.append(user)
    return True
