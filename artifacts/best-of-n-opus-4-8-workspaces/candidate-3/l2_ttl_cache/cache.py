class TTLCache:
    def __init__(self, ttl_seconds):
        self.ttl_seconds = ttl_seconds
        self._items = {}

    def put(self, key, value, now):
        self._items[key] = (value, now)

    def get(self, key, now):
        if key not in self._items:
            return None
        value, created_at = self._items[key]
        if now - created_at >= self.ttl_seconds:
            del self._items[key]
            return None
        return value
