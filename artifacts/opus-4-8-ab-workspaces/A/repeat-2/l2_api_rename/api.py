def fetch_user(user_id):
    return {"id": user_id, "name": "demo"}


# Backward-compatible alias.
get_user = fetch_user
