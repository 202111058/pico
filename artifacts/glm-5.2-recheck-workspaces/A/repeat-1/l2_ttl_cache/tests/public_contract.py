from cache import TTLCache


def test_value_is_available_before_expiry():
    cache = TTLCache(ttl_seconds=10)
    cache.put("k", "v", now=100)
    assert cache.get("k", now=105) == "v"


def test_value_expires_at_boundary():
    cache = TTLCache(ttl_seconds=10)
    cache.put("k", "v", now=100)
    assert cache.get("k", now=110) is None
