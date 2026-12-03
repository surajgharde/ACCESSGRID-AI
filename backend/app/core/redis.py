"""Redis connection helpers with graceful degradation for local development."""

from __future__ import annotations

import logging

from redis.asyncio import Redis

from app.core.config import get_settings

logger = logging.getLogger(__name__)
_redis: Redis | None = None
_redis_disabled = False


async def get_redis() -> Redis | None:
    global _redis, _redis_disabled
    settings = get_settings()
    if not settings.redis_enabled or _redis_disabled:
        return None
    if _redis is None:
        _redis = Redis.from_url(settings.redis_url, decode_responses=True)
        try:
            await _redis.ping()
        except Exception as exc:  # pragma: no cover - environment dependent
            logger.warning("redis_unavailable", extra={"error": str(exc)})
            await _redis.aclose()
            _redis = None
            _redis_disabled = True
            return None
    return _redis


async def ping_redis() -> bool:
    client = await get_redis()
    if client is None:
        return False
    try:
        return bool(await client.ping())
    except Exception:
        return False


async def close_redis() -> None:
    global _redis
    if _redis is not None:
        await _redis.aclose()
        _redis = None


def reset_redis_state() -> None:
    """Test helper."""
    global _redis, _redis_disabled
    _redis = None
    _redis_disabled = False
