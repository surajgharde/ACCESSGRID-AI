"""Publication moderation endpoints."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Principal, request_ip_hash, require_admin
from app.core.errors import NotFoundError, ValidationError
from app.db.session import get_db
from app.models.enums import IssueStatus, PublicMediaStatus
from app.models.reporting import IssueReportLink, ReportMedia
from app.schemas.authority import MediaModerationRequest
from app.schemas.reports import MediaOut, ModerationDecisionRequest
from app.services import issues as issue_service
from app.services import media as media_service

router = APIRouter(prefix="/moderation", tags=["moderation"])


async def _media_linked_to_issue(
    db: AsyncSession, issue_id: uuid.UUID, media_id: uuid.UUID
) -> ReportMedia:
    media = (
        await db.execute(
            select(ReportMedia)
            .join(IssueReportLink, IssueReportLink.report_id == ReportMedia.report_id)
            .where(IssueReportLink.issue_id == issue_id, ReportMedia.id == media_id)
        )
    ).scalar_one_or_none()
    if media is None:
        raise NotFoundError("Media is not linked to this issue")
    return media


@router.post("/issues/{issue_id}/decision")
async def decide_issue_publication(
    issue_id: uuid.UUID,
    payload: ModerationDecisionRequest,
    request: Request,
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    issue = await issue_service.get_issue_for_authority(db, issue_id, principal)
    if issue.status != IssueStatus.PENDING_REVIEW:
        raise ValidationError("Issue is not awaiting moderation", code="MODERATION_NOT_ALLOWED")
    if payload.approve:
        transitioned = await issue_service.transition_issue(
            db,
            issue=issue,
            target=IssueStatus.PUBLISHED,
            actor=principal,
            reason=payload.reason or "Moderation approved publication",
            request_id=getattr(request.state, "request_id", None),
            ip_hash=request_ip_hash(request),
        )
        published_media = []
        for media_id in payload.publish_media_ids:
            media = await _media_linked_to_issue(db, issue_id, media_id)
            approved = await media_service.approve_media_publication(
                db,
                media,
                admin=principal,
                approve=True,
                note=payload.reason or "Approved with issue publication",
                request_id=getattr(request.state, "request_id", None),
                ip_hash=request_ip_hash(request),
            )
            published_media.append(str(approved.id))
        return {
            "issue_id": str(issue_id),
            "status": transitioned.status.value,
            "is_public": transitioned.is_public,
            "published_media_ids": published_media,
            "note": "Internal publication only; no external government submission was made.",
        }
    if not payload.reason:
        raise ValidationError("A reason is required to reject publication")
    transitioned = await issue_service.transition_issue(
        db,
        issue=issue,
        target=IssueStatus.REJECTED,
        actor=principal,
        reason=payload.reason,
        request_id=getattr(request.state, "request_id", None),
        ip_hash=request_ip_hash(request),
    )
    return {
        "issue_id": str(issue_id),
        "status": transitioned.status.value,
        "is_public": False,
        "published_media_ids": [],
    }


@router.post("/issues/{issue_id}/duplicate")
async def mark_issue_duplicate(
    issue_id: uuid.UUID,
    request: Request,
    reason: str = Query(min_length=3, max_length=1000),
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    issue = await issue_service.get_issue_for_authority(db, issue_id, principal)
    transitioned = await issue_service.transition_issue(
        db,
        issue=issue,
        target=IssueStatus.DUPLICATE,
        actor=principal,
        reason=reason,
        request_id=getattr(request.state, "request_id", None),
        ip_hash=request_ip_hash(request),
    )
    return {"issue_id": str(issue_id), "status": transitioned.status.value}


@router.post("/media/{media_id}", response_model=MediaOut)
async def moderate_media(
    media_id: uuid.UUID,
    payload: MediaModerationRequest,
    request: Request,
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> MediaOut:
    media = await db.get(ReportMedia, media_id)
    if media is None:
        raise NotFoundError("Media not found")
    updated = await media_service.approve_media_publication(
        db,
        media,
        admin=principal,
        approve=payload.approve,
        note=payload.note,
        request_id=getattr(request.state, "request_id", None),
        ip_hash=request_ip_hash(request),
    )
    return MediaOut.model_validate(updated)


@router.post("/media/{media_id}/redacted-upload", response_model=MediaOut)
async def upload_redacted_media(
    media_id: uuid.UUID,
    file: Annotated[UploadFile, File()],
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    note: str | None = Query(None, max_length=500),
) -> MediaOut:
    media = await db.get(ReportMedia, media_id)
    if media is None:
        raise NotFoundError("Media not found")
    data = await file.read()
    updated = await media_service.replace_with_redacted_copy(
        db,
        media=media,
        admin=principal,
        data=data,
        declared_mime=file.content_type,
        note=note,
    )
    return MediaOut.model_validate(updated)
