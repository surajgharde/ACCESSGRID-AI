"""Transactional outbox and idempotent side-effect dispatch."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import get_session_factory
from app.models.enums import NotificationType
from app.models.operations import Notification, OutboxEvent
from app.services.events import publish_public_event

logger = logging.getLogger(__name__)


async def enqueue_outbox(
    db: AsyncSession,
    *,
    event_type: str,
    aggregate_type: str,
    aggregate_id: uuid.UUID,
    idempotency_key: str,
    payload: dict[str, Any],
) -> OutboxEvent | None:
    stmt = (
        pg_insert(OutboxEvent)
        .values(
            event_type=event_type,
            aggregate_type=aggregate_type,
            aggregate_id=aggregate_id,
            idempotency_key=idempotency_key,
            payload=payload,
            created_at=datetime.now(timezone.utc),
        )
        .on_conflict_do_nothing(index_elements=[OutboxEvent.idempotency_key])
        .returning(OutboxEvent.id)
    )
    result = await db.execute(stmt)
    row = result.scalar_one_or_none()
    if row is None:
        return None
    return await db.get(OutboxEvent, row)


def build_payload(
    *,
    notification_type: NotificationType | None,
    title: str | None = None,
    body: str | None = None,
    link: str | None = None,
    recipients: list[uuid.UUID] | None = None,
    public_event: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "notification": (
            {
                "type": notification_type.value if notification_type else None,
                "title": title,
                "body": body,
                "link": link,
            }
            if notification_type
            else None
        ),
        "recipients": [str(r) for r in (recipients or [])],
        "public_event": public_event,
    }


async def dispatch_outbox_event(event_id: uuid.UUID) -> bool:
    """Process one outbox event. Safe to run repeatedly."""
    factory = get_session_factory()
    async with factory() as db:
        result = await db.execute(
            select(OutboxEvent).where(OutboxEvent.id == event_id).with_for_update(skip_locked=True)
        )
        event = result.scalar_one_or_none()
        if event is None or event.published_at is not None:
            return False
        payload = event.payload or {}
        notification = payload.get("notification")
        recipients = payload.get("recipients") or []
        created = 0
        if notification and notification.get("type"):
            try:
                notif_type = NotificationType(notification["type"])
            except ValueError:
                notif_type = None
            if notif_type is not None:
                for recipient in recipients:
                    try:
                        user_id = uuid.UUID(str(recipient))
                    except (ValueError, TypeError):
                        continue
                    stmt = (
                        pg_insert(Notification)
                        .values(
                            user_id=user_id,
                            type=notif_type,
                            title=(notification.get("title") or "ACCESSGRID update")[:220],
                            body=notification.get("body") or "",
                            event_key=f"{event.id}:{user_id}",
                            payload={
                                "link": notification.get("link"),
                                "aggregate_id": str(event.aggregate_id),
                                "event_type": event.event_type,
                            },
                            created_at=datetime.now(timezone.utc),
                        )
                        .on_conflict_do_nothing(
                            index_elements=[Notification.user_id, Notification.event_key]
                        )
                    )
                    await db.execute(stmt)
                    created += 1
        public_event = payload.get("public_event")
        if public_event and public_event.get("data") is not None:
            await publish_public_event(
                public_event.get("type") or "issue.updated", public_event["data"]
            )
        event.published_at = datetime.now(timezone.utc)
        event.attempts = (event.attempts or 0) + 1
        await db.commit()
        logger.info(
            "outbox_event_dispatched",
            extra={"event_type": event.event_type, "notifications_created": created},
        )
        return True


async def schedule_outbox_dispatch(event_ids: list[uuid.UUID]) -> None:
    """Dispatch after the owning transaction has committed."""
    if not event_ids:
        return
    settings = get_settings()
    if settings.task_dispatch == "celery":
        try:
            from app.workers.celery_app import celery_app

            for event_id in event_ids:
                celery_app.send_task(
                    "app.workers.tasks.process_outbox_event_task", args=[str(event_id)]
                )
            return
        except Exception as exc:  # pragma: no cover - broker dependent
            logger.warning("celery_dispatch_unavailable", extra={"error": str(exc)})
    for event_id in event_ids:
        await dispatch_outbox_event(event_id)


async def process_pending_outbox(limit: int | None = None) -> int:
    settings = get_settings()
    factory = get_session_factory()
    processed = 0
    async with factory() as db:
        result = await db.execute(
            select(OutboxEvent.id)
            .where(OutboxEvent.published_at.is_(None))
            .order_by(OutboxEvent.created_at)
            .limit(limit or settings.outbox_batch_size)
            .with_for_update(skip_locked=True)
        )
        ids = [row[0] for row in result.all()]
    for event_id in ids:
        if await dispatch_outbox_event(event_id):
            processed += 1
    return processed


async def mark_event_failed(event_id: uuid.UUID, error: str) -> None:
    factory = get_session_factory()
    async with factory() as db:
        await db.execute(
            update(OutboxEvent)
            .where(OutboxEvent.id == event_id)
            .values(attempts=OutboxEvent.attempts + 1, last_error=error[:2000])
        )
        await db.commit()
