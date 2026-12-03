"""Rate limiting for authentication and sensitive operations.

Redis is the production backend. A bounded in-process fallback keeps local
development functional when Redis is not running; the readiness probe reports
the degraded state explicitly.
"""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict, deque

from app.core.redis import get_redis


class RateLimiter:
    def __init__(self) -> None:
        self._memory: dict[str, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    async def check(
        self, key: str, *, limit: int, window_seconds: int = 60
    ) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        redis = await get_redis()
        if redis is not None:
            redis_key = f"accessgrid:rate:{key}"
            try:
                count = await redis.incr(redis_key)
                if count == 1:
                    await redis.expire(redis_key, window_seconds)
                if count > limit:
                    ttl = await redis.ttl(redis_key)
                    return False, max(1, int(ttl))
                return True, 0
            except Exception:
                # Fall through to the in-memory limiter rather than fail open.
                pass
        now = time.monotonic()
        async with self._lock:
            bucket = self._memory[key]
            while bucket and now - bucket[0] > window_seconds:
                bucket.popleft()
            if len(bucket) >= limit:
                retry_after = max(1, int(window_seconds - (now - bucket[0])))
                return False, retry_after
            bucket.append(now)
            return True, 0

    async def reset(self) -> None:
        async with self._lock:
            self._memory.clear()


rate_limiter = RateLimiter()
