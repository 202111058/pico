def fetch_user(user_id):
    return {"id": user_id, "name": "demo"}


def get_user(user_id):
    """Backward-compatible alias for fetch_user."""
    return fetch_user(user_id)
