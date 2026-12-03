"""Government submission tracking and complaint document downloads."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Principal, request_ip_hash, require_admin, require_staff
from app.core.errors import NotFoundError, ValidationError
from app.db.session import get_db
from app.models.enums import ExternalSubmissionStatus
from app.models.reporting import ExternalSubmission
from app.schemas.authority import (
    ExternalSubmissionCreate,
    ExternalSubmissionOut,
    ExternalSubmissionUpdate,
)
from app.services import government as government_service
from app.services import issues as issue_service
from app.services.audit import record_audit

router = APIRouter(prefix="/authority", tags=["government submission"])


def _submission_out(submission: ExternalSubmission) -> ExternalSubmissionOut:
    return ExternalSubmissionOut(
        id=submission.id,
        issue_id=submission.issue_id,
        channel=submission.channel,
        status=submission.status.value,
        external_reference=submission.external_reference,
        error_message=submission.error_message,
        payload=submission.payload or {},
        created_at=submission.created_at,
        updated_at=submission.updated_at,
    )


@router.post(
    "/issues/{issue_id}/external-submissions",
    response_model=ExternalSubmissionOut,
    status_code=201,
)
async def create_submission(
    issue_id: uuid.UUID,
    payload: ExternalSubmissionCreate,
    request: Request,
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> ExternalSubmissionOut:
    issue = await issue_service.get_issue_for_authority(db, issue_id, principal)
    submission = await government_service.create_external_submission(
        db,
        issue=issue,
        channel=payload.channel,
        actor=principal,
        request_id=getattr(request.state, "request_id", None),
        ip_hash=request_ip_hash(request),
    )
    return _submission_out(submission)


@router.get(
    "/issues/{issue_id}/external-submissions",
    response_model=list[ExternalSubmissionOut],
)
async def list_submissions(
    issue_id: uuid.UUID,
    principal: Principal = Depends(require_staff),
    db: AsyncSession = Depends(get_db),
) -> list[ExternalSubmissionOut]:
    await issue_service.get_issue_for_authority(db, issue_id, principal)
    rows = (
        await db.execute(
            select(ExternalSubmission)
            .where(ExternalSubmission.issue_id == issue_id)
            .order_by(ExternalSubmission.created_at.desc())
        )
    ).scalars().all()
    return [_submission_out(row) for row in rows]


@router.patch("/external-submissions/{submission_id}", response_model=ExternalSubmissionOut)
async def update_submission(
    submission_id: uuid.UUID,
    payload: ExternalSubmissionUpdate,
    request: Request,
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> ExternalSubmissionOut:
    submission = await db.get(ExternalSubmission, submission_id)
    if submission is None:
        raise NotFoundError("External submission not found")
    issue = await issue_service.get_issue_for_authority(db, submission.issue_id, principal)
    if payload.status == ExternalSubmissionStatus.SUBMITTED:
        raise ValidationError(
            "SUBMITTED can only be set by a verified external adapter after a real successful response",
            code="SUBMITTED_STATUS_NOT_MANUAL",
        )
    if payload.status not in {
        ExternalSubmissionStatus.ACKNOWLEDGED,
        ExternalSubmissionStatus.FAILED,
    }:
        raise ValidationError("Only ACKNOWLEDGED or FAILED can be recorded manually")
    submission.status = payload.status
    if payload.external_reference:
        submission.external_reference = payload.external_reference
    if payload.note:
        submission.error_message = payload.note if payload.status == ExternalSubmissionStatus.FAILED else None
        submission.payload = {**(submission.payload or {}), "manual_note": payload.note}
    await record_audit(
        db,
        action="EXTERNAL_SUBMISSION_UPDATED",
        entity_type="external_submission",
        entity_id=submission.id,
        actor_user_id=principal.id,
        after={
            "issue_id": str(issue.id),
            "status": submission.status.value,
            "external_reference": submission.external_reference,
        },
        request_id=getattr(request.state, "request_id", None),
        ip_hash=request_ip_hash(request),
    )
    await db.commit()
    await db.refresh(submission)
    return _submission_out(submission)


@router.get("/issues/{issue_id}/complaint-document")
async def download_complaint_document(
    issue_id: uuid.UUID,
    principal: Principal = Depends(require_staff),
    db: AsyncSession = Depends(get_db),
) -> Response:
    issue = await issue_service.get_issue_for_authority(db, issue_id, principal)
    pdf, filename = await government_service.complaint_document_bytes(db, issue)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Accessgrid-Notice": "Internal document; not proof of government submission",
        },
    )
