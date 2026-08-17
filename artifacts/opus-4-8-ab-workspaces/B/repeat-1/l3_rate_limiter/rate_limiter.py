import threading
import time
from collections import deque


class RateLimiter:
    def __init__(self, max_requests, window_seconds):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.requests = deque()
        self._lock = threading.Lock()
    
    def allow_request(self):
        """Check if request is allowed."""
        # 错误：在并发场景下不是线程安全的
        now = time.time()
        if len(self.requests) < self.max_requests:
            self.requests.append(now)
            return True
        return False
