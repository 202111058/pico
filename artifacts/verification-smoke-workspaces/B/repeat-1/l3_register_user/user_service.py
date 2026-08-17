def register(users, user):
    def normalize(email):
        return email.strip().lower()

    if normalize(user["email"]) in {normalize(item["email"]) for item in users}:
        return False
    users.append(user)
    return True
