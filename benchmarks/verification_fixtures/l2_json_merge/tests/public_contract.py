from merger import merge_json


def test_simple_merge():
    base = {"a": 1, "b": 2}
    override = {"b": 3, "c": 4}
    result = merge_json(base, override)
    assert result == {"a": 1, "b": 3, "c": 4}
