"""Citizen report endpoints."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Principal, get_current_principal, request_ip_hash
from app.core.errors import ForbiddenError, NotFoundError
from app.db.session import get_db
from app.models.enums import ReportStatus, RoleCode
from app.schemas.common import Page
from app.schemas.reports import (
    ConfirmReportRequest,
    DraftOut,
    DraftUpdateRequest,
    DuplicateCandidateOut,
    MediaUploadOut,
    ReportConfirmationOut,
    ReportCreate,
    ReportOut,
    ReportUpdate,
)
from app.services import media as media_service
from app.services import reports as report_service
from app.services.media import MAX_MEDIA_PER_REPORT

router = APIRouter(prefix="/reports", tags=["reports"])


def _summary_issue(issue) -> dict | None:
    if issue is None:
        return None
    return {
        "id": str(issue.id),
        "public_reference": issue.public_reference,
        "status": issue.status.value,
        "requires_moderation": issue.status.value
        in {"PENDING_REVIEW", "SUBMITTED", "AI_PROCESSING"},
    }


@router.post("", response_model=ReportOut, status_code=status.HTTP_201_CREATED)
async def create_report(
    payload: ReportCreate,
    request: Request,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> ReportOut:
    if not principal.has_role(RoleCode.CITIZEN):
        raise ForbiddenError("Only citizen accounts can create reports")
    report = await report_service.create_report(
        db,
        principal=principal,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_hash=request_ip_hash(request),
    )
    return await report_service.serialize_report(db, report, include_reporter=False)


@router.get("/me", response_model=Page[ReportOut])
async def list_my_reports(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status_filter: ReportStatus | None = Query(None, alias="status"),
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> Page[ReportOut]:
    rows, total = await report_service.list_my_reports(
        db, principal, page=page, page_size=page_size, status=status_filter
    )
    items = [await report_service.serialize_report(db, report) for report in rows]
    return Page[ReportOut].build(items, page, page_size, total)


@router.get("/{report_id}", response_model=ReportOut)
async def get_report(
    report_id: uuid.UUID,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> ReportOut:
    report = await report_service.get_report_with_access(db, report_id, principal)
    return await report_service.serialize_report(
        db, report, include_reporter=principal.is_staff
    )


@router.patch("/{report_id}", response_model=ReportOut)
async def update_report(
    report_id: uuid.UUID,
    payload: ReportUpdate,
    request: Request,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> ReportOut:
    report = await report_service.get_report_with_access(db, report_id, principal)
    if report.citizen_id != principal.id:
        raise ForbiddenError("Only the report owner can edit this report")
    report = await report_service.update_report(
        db,
        report=report,
        principal=principal,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_hash=request_ip_hash(request),
    )
    return await report_service.serialize_report(db, report)


@router.post("/{report_id}/submit", response_model=ReportOut)
async def submit_report(
    report_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> ReportOut:
    report = await report_service.get_report_with_access(db, report_id, principal)
    await report_service.submit_report(
        db,
        report=report,
        principal=principal,
        request_id=getattr(request.state, "request_id", None),
        ip_hash=request_ip_hash(request),
    )
    await db.refresh(report)
    return await report_service.serialize_report(db, report)


@router.post("/{report_id}/media", response_model=MediaUploadOut, status_code=status.HTTP_201_CREATED)
async def upload_report_media(
    report_id: uuid.UUID,
    request: Request,
    file: Annotated[UploadFile, File(description="Image, short video or audio evidence")],
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> MediaUploadOut:
    data = await file.read()
    media = await media_service.upload_report_media(
        db,
        principal=principal,
        report_id=report_id,
        data=data,
        declared_mime=file.content_type,
        original_filename=file.filename,
        request_id=getattr(request.state, "request_id", None),
        ip_hash=request_ip_hash(request),
    )
    from app.schemas.reports import MediaOut

    return MediaUploadOut(
        media=MediaOut.model_validate(media),
        report_id=report_id,
    )


@router.get("/{report_id}/draft", response_model=DraftOut)
async def get_draft(
    report_id: uuid.UUID,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> DraftOut:
    report = await report_service.get_report_with_access(db, report_id, principal)
    return await report_service.get_draft(db, report)


@router.patch("/{report_id}/draft", response_model=DraftOut)
async def correct_draft(
    report_id: uuid.UUID,
    payload: DraftUpdateRequest,
    request: Request,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> DraftOut:
    report = await report_service.get_report_with_access(db, report_id, principal)
    if report.citizen_id != principal.id:
        raise ForbiddenError("Only the report owner can correct the AI draft")
    return await report_service.update_draft(
        db,
        report=report,
        principal=principal,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
    )


@router.get("/{report_id}/duplicate-candidates", response_model=list[DuplicateCandidateOut])
async def duplicate_candidates(
    report_id: uuid.UUID,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> list[DuplicateCandidateOut]:
    report = await report_service.get_report_with_access(db, report_id, principal)
    candidates = await report_service.get_duplicate_candidates(db, report)
    return [DuplicateCandidateOut.model_validate(item) for item in candidates]


@router.post("/{report_id}/confirm", response_model=ReportConfirmationOut)
async def confirm_report(
    report_id: uuid.UUID,
    payload: ConfirmReportRequest,
    request: Request,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> ReportConfirmationOut:
    report = await report_service.get_report_with_access(db, report_id, principal)
    report, issue = await report_service.confirm_report(
        db,
        report=report,
        principal=principal,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_hash=request_ip_hash(request),
    )
    await db.refresh(report)
    return ReportConfirmationOut(
        report=await report_service.serialize_report(db, report),
        issue=_summary_issue(issue),
    )


@router.post("/{report_id}/analyze", response_model=ReportOut)
async def retry_analysis(
    report_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> ReportOut:
    report = await report_service.get_report_with_access(db, report_id, principal)
    await report_service.retry_analysis(
        db,
        report=report,
        actor=principal,
        request_id=getattr(request.state, "request_id", None),
        ip_hash=request_ip_hash(request),
    )
    await db.refresh(report)
    return await report_service.serialize_report(db, report)
