"""S4: Sliding-window rate limiter enforcing max requests per second from scope.yaml."""
from __future__ import annotations

import asyncio
import time
from collections import deque


class SlidingWindowRateLimiter:
    """Enforces at most `max_per_second` requests in any rolling 1.0-second window."""

    def __init__(self, max_per_second: int = 5, window_seconds: float = 1.0) -> None:
        self.max_per_second = max_per_second
        self.window_seconds = window_seconds
        self._timestamps: deque[float] = deque()
        self._lock = asyncio.Lock()

    async def check_and_record(self) -> tuple[bool, float]:
        """Return (allowed, retry_after_seconds)."""
        async with self._lock:
            now = time.monotonic()
            cutoff = now - self.window_seconds
            while self._timestamps and self._timestamps[0] <= cutoff:
                self._timestamps.popleft()

            if len(self._timestamps) >= self.max_per_second:
                retry_after = max(0.01, self.window_seconds - (now - self._timestamps[0]))
                return False, round(retry_after, 3)

            self._timestamps.append(now)
            return True, 0.0

    def reset(self) -> None:
        self._timestamps.clear()
