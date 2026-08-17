from query_builder import build_query


def test_build_query():
    query = build_query("users", "name", "Alice")
    assert "Alice" in query
