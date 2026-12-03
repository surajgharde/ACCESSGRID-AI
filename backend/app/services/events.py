"""Reliable public-event publishing with Redis Streams and a test fallback."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections import deque
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

from app.core.redis import get_redis

logger = logging.getLogger(__name__)

PUBLIC_STREAM = "accessgrid:public_events"
STREAM_MAXLEN = 2000


@dataclass(frozen=True)
class PublicEvent:
    id: str
    type: str
    data: dict[str, Any]


class MemoryEventBroker:
    """Process-local fallback used only when Redis is unavailable or in tests."""

    def __init__(self) -> None:
        self._events: deque[PublicEvent] = deque(maxlen=500)
        self._sequence = 0
        self._condition = asyncio.Condition()

    async def publish(self, event_type: str, data: dict[str, Any]) -> str:
        async with self._condition:
            self._sequence += 1
            event_id = f"{int(time.time() * 1000)}-{self._sequence}"
            self._events.append(PublicEvent(id=event_id, type=event_type, data=data))
            self._condition.notify_all()
            return event_id

    async def subscribe(self, last_event_id: str | None) -> AsyncIterator[PublicEvent | None]:
        cursor = last_event_id
        while True:
            ready: list[PublicEvent] = []
            async with self._condition:
                if cursor is None:
                    cursor = self._events[-1].id if self._events else "0-0"
                else:
                    found = [e for e in self._events if e.id == cursor]
                    if found:
                        idx = self._events.index(found[0])
                        ready = list(self._events)[idx + 1 :]
                    else:
                        ready = [e for e in self._events if e.id > cursor]
                if not ready:
                    try:
                        await asyncio.wait_for(self._condition.wait(), timeout=15)
                    except asyncio.TimeoutError:
                        yield None
                        continue
                    ready = [e for e in self._events if e.id > cursor]
            for event in ready:
                cursor = event.id
                yield event

    async def reset(self) -> None:
        async with self._condition:
            self._events.clear()
            self._sequence = 0


class RedisEventBroker:
    async def publish(self, event_type: str, data: dict[str, Any]) -> str | None:
        redis = await get_redis()
        if redis is None:
            return None
        try:
            entry_id = await redis.xadd(
                PUBLIC_STREAM,
                {"type": event_type, "data": json.dumps(data, default=str)},
                maxlen=STREAM_MAXLEN,
                approximate=True,
            )
            return str(entry_id)
        except Exception as exc:  # pragma: no cover - environment dependent
            logger.warning("public_event_publish_failed", extra={"error": str(exc)})
            return None

    async def subscribe(self, last_event_id: str | None) -> AsyncIterator[PublicEvent | None]:
        redis = await get_redis()
        if redis is None:
            return
        cursor = last_event_id or "$"
        while True:
            try:
                response = await redis.xread(
                    {PUBLIC_STREAM: cursor}, count=100, block=15000
                )
            except Exception as exc:  # pragma: no cover
                logger.warning("public_event_subscribe_failed", extra={"error": str(exc)})
                await asyncio.sleep(2)
                yield None
                continue
            if not response:
                yield None
                continue
            for _stream, entries in response:
                for entry_id, fields in entries:
                    cursor = str(entry_id)
                    raw_data = fields.get("data", "{}")
                    try:
                        payload = json.loads(raw_data)
                    except json.JSONDecodeError:
                        logger.warning("public_event_invalid_payload", extra={"id": entry_id})
                        continue
                    yield PublicEvent(
                        id=str(entry_id),
                        type=str(fields.get("type", "issue.updated")),
                        data=payload,
                    )


_memory_broker = MemoryEventBroker()
_redis_broker = RedisEventBroker()


async def publish_public_event(event_type: str, data: dict[str, Any]) -> str:
    """Publish to Redis Streams; fall back to the in-process broker if needed.

    The event ID is returned and becomes the SSE `id:` so clients can resume
    with Last-Event-ID after a reconnect.
    """
    redis_id = await _redis_broker.publish(event_type, data)
    # Always mirror into the local broker so a process without Redis (or a
    # transient Redis outage) still serves its own connected clients.
    local_id = await _memory_broker.publish(event_type, data)
    return redis_id or local_id


async def subscribe_public_events(last_event_id: str | None) -> AsyncIterator[PublicEvent | None]:
    redis = await get_redis()
    broker = _redis_broker if redis is not None else _memory_broker
    async for event in broker.subscribe(last_event_id):
        yield event


async def reset_broker() -> None:
    await _memory_broker.reset()
