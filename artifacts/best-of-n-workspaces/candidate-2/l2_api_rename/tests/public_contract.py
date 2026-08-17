from api import fetch_user, get_user


def test_new_api_shape():
    assert fetch_user(7)["id"] == 7


def test_existing_api_shape():
    assert get_user(7)["id"] == 7
