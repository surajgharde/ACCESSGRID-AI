"""Public civic issue endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Principal, get_current_principal
from app.core.errors import ValidationError
from app.db.session import get_db
from app.models.enums import IssueCategory, IssueStatus, Severity
from app.models.reporting import ReportMedia
from app.schemas.common import BBox, Page
from app.schemas.issues import (
    IssueConfirmationOut,
    IssueConfirmationRequest,
    IssueDetailPublicOut,
    IssuePublicOut,
    IssueTimelineEntry,
)
from app.services import issues as issue_service

router = APIRouter(prefix="/issues", tags=["civic issues"])


def _parse_bbox(raw: str | None) -> BBox | None:
    if not raw:
        return None
    try:
        return BBox.parse(raw)
    except ValueError as exc:
        raise ValidationError(f"Invalid bbox: {exc}", code="INVALID_BBOX") from exc


@router.get("", response_model=Page[IssuePublicOut])
async def list_issues(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    category: IssueCategory | None = None,
    subcategory: str | None = None,
    severity: Severity | None = None,
    issue_status: IssueStatus | None = Query(None, alias="status"),
    city_id: uuid.UUID | None = None,
    ward_id: uuid.UUID | None = None,
    department_id: uuid.UUID | None = None,
    search: str | None = Query(None, max_length=120),
    bbox: str | None = Query(None, description="min_lon,min_lat,max_lon,max_lat"),
    sort: str = Query("-first_reported_at"),
    db: AsyncSession = Depends(get_db),
) -> Page[IssuePublicOut]:
    items, total = await issue_service.list_public_issues(
        db,
        page=page,
        page_size=page_size,
        category=category.value if category else None,
        subcategory=subcategory,
        severity=severity.value if severity else None,
        status=issue_status.value if issue_status else None,
        city_id=city_id,
        ward_id=ward_id,
        department_id=department_id,
        search=search,
        bbox=_parse_bbox(bbox),
        sort=sort,
    )
    return Page[IssuePublicOut].build(items, page, page_size, total)


@router.get("/{issue_id}", response_model=IssueDetailPublicOut)
async def get_issue(
    issue_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> IssueDetailPublicOut:
    issue = await issue_service.get_public_issue(db, issue_id)
    result = await issue_service.serialize_public_issue(db, issue, detail=True)
    assert isinstance(result, IssueDetailPublicOut)
    return result


@router.get("/{issue_id}/timeline", response_model=list[IssueTimelineEntry])
async def issue_timeline(
    issue_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> list[IssueTimelineEntry]:
    issue = await issue_service.get_public_issue(db, issue_id)
    result = await issue_service.serialize_public_issue(db, issue, detail=True)
    return result.timeline  # type: ignore[union-attr]


@router.post("/{issue_id}/confirm", response_model=IssueConfirmationOut)
async def confirm_issue(
    issue_id: uuid.UUID,
    payload: IssueConfirmationRequest,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> IssueConfirmationOut:
    issue = await issue_service.get_public_issue(db, issue_id)
    if payload.media_id is not None:
        media = await db.get(ReportMedia, payload.media_id)
        if media is None or media.uploader_id != principal.id:
            raise ValidationError("Evidence media must belong to you", code="MEDIA_NOT_OWNED")
    count, already = await issue_service.confirm_issue(
        db,
        issue=issue,
        citizen=principal,
        comment=payload.comment,
        media_id=payload.media_id,
        request_id=None,
    )
    from datetime import datetime, timezone

    return IssueConfirmationOut(
        issue_id=issue.id,
        confirmation_count=count,
        confirmed_at=datetime.now(timezone.utc),
        already_confirmed=already,
    )
