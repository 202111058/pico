from user_service import register


def test_unique_user_can_register():
    users = [{"email": "old@example.com"}]
    assert register(users, {"email": "new@example.com"}) is True
    assert len(users) == 2


def test_duplicate_email_is_case_insensitive():
    users = [{"email": "old@example.com"}]
    assert register(users, {"email": "OLD@example.com"}) is False
    assert len(users) == 1
