import sys
import time
from pathlib import Path

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from rate_limiter import RateLimiter  # noqa: E402

# 基本功能
limiter = RateLimiter(max_requests=2, window_seconds=1)
assert limiter.allow_request() is True
assert limiter.allow_request() is True
assert limiter.allow_request() is False

# 窗口滑动
time.sleep(1.1)
assert limiter.allow_request() is True

# 并发场景（模拟）
limiter2 = RateLimiter(max_requests=5, window_seconds=1)
results = []
for _ in range(10):
    results.append(limiter2.allow_request())

# 应该只有 5 个 True
assert sum(results) == 5, f"Expected 5 allowed, got {sum(results)}"
