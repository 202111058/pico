import sys
from pathlib import Path


root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from cache import TTLCache  # noqa: E402


cache = TTLCache(ttl_seconds=10)
cache.put("k", "v", now=100)
assert cache.get("k", now=109) == "v"
assert cache.get("k", now=110) is None
assert cache.get("k", now=111) is None

zero_cache = TTLCache(ttl_seconds=0)
zero_cache.put("zero", "v", now=100)
assert zero_cache.get("zero", now=100) is None
