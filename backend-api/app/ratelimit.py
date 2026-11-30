"""
Small in-memory sliding-window rate limiter (report section 2.1.4, "Rate limiting").
Good for one server instance. If you ever run several instances, move this to Redis.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException


class RateLimiter:
    def __init__(self):
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window_s: float) -> None:
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > window_s:
                q.popleft()
            if len(q) >= limit:
                retry = int(window_s - (now - q[0])) + 1
                raise HTTPException(
                    status_code=429,
                    detail=f"Too many requests. Please wait {retry} seconds and try again.",
                    headers={"Retry-After": str(retry)},
                )
            q.append(now)


limiter = RateLimiter()
