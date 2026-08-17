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
        """Atomically check and record a request within the current window."""
        with self._lock:
            now = time.time()
            cutoff = now - self.window_seconds

            while self.requests and self.requests[0] <= cutoff:
                self.requests.popleft()

            if len(self.requests) >= self.max_requests:
                return False

            self.requests.append(now)
            return True
