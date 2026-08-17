from api import fetch_user


def display_user(user_id):
    user = fetch_user(user_id)
    return user["name"]
