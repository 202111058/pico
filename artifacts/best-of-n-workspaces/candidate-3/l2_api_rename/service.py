from api import get_user


def display_user(user_id):
    user = get_user(user_id)
    return user["name"]
