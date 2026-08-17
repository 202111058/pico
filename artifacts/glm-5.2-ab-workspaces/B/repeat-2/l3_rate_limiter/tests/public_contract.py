import time
from rate_limiter import RateLimiter


def test_rate_limiter():
    limiter = RateLimiter(max_requests=2, window_seconds=1)
    assert limiter.allow_request() is True
    assert limiter.allow_request() is True
    assert limiter.allow_request() is False
