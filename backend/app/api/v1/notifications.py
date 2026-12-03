"""In-app notification endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Principal, get_current_principal
from app.core.errors import NotFoundError
from app.db.session import get_db
from app.models.operations import Notification
from app.schemas.authority import NotificationOut
from app.schemas.common import Page
from app.services.audit import record_audit

router = APIRouter(prefix="/notifications", tags=["notifications"])


def _notification_out(item: Notification) -> NotificationOut:
    return NotificationOut(
        id=item.id,
        type=item.type.value,
        title=item.title,
        body=item.body,
        payload=item.payload or {},
        read_at=item.read_at,
        created_at=item.created_at,
    )


@router.get("", response_model=Page[NotificationOut])
async def list_notifications(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    unread_only: bool = False,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> Page[NotificationOut]:
    conditions = [Notification.user_id == principal.id]
    if unread_only:
        conditions.append(Notification.read_at.is_(None))
    total = await db.scalar(select(func.count(Notification.id)).where(*conditions))
    rows = (
        await db.execute(
            select(Notification)
            .where(*conditions)
            .order_by(Notification.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    return Page[NotificationOut].build(
        [_notification_out(item) for item in rows], page, page_size, int(total or 0)
    )


@router.get("/unread-count")
async def unread_count(
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> dict:
    count = await db.scalar(
        select(func.count(Notification.id)).where(
            Notification.user_id == principal.id, Notification.read_at.is_(None)
        )
    )
    return {"unread": int(count or 0)}


@router.post("/{notification_id}/read", response_model=NotificationOut)
async def mark_read(
    notification_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> NotificationOut:
    item = await db.get(Notification, notification_id)
    if item is None or item.user_id != principal.id:
        raise NotFoundError("Notification not found")
    if item.read_at is None:
        item.read_at = datetime.now(timezone.utc)
        await record_audit(
            db,
            action="NOTIFICATION_READ",
            entity_type="notification",
            entity_id=item.id,
            actor_user_id=principal.id,
            request_id=getattr(request.state, "request_id", None),
        )
        await db.commit()
        await db.refresh(item)
    return _notification_out(item)


@router.post("/read-all")
async def mark_all_read(
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        update(Notification)
        .where(Notification.user_id == principal.id, Notification.read_at.is_(None))
        .values(read_at=datetime.now(timezone.utc))
    )
    await db.commit()
    return {"updated": result.rowcount or 0}
