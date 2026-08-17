from api import fetch_user


def display_user(user_id):
    user = get_user(user_id)
    return user["name"]
