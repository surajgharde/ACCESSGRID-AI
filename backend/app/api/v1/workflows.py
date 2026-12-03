"""Municipal workflow additions: evidence, verification, priority and SLA."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Principal, request_ip_hash, require_admin, require_staff
from app.core.errors import NotFoundError, ValidationError
from app.db.session import get_db
from app.models.reporting import VerificationEvent
from app.schemas.authority import (
    EdgeLinkDecisionRequest,
    IssueAttributeUpdate,
    PriorityOut,
    PriorityOverrideRequest,
    RequestInfoRequest,
    VerificationDecisionRequest,
    VerificationEventOut,
)
from app.services import analytics as analytics_service
from app.services import issues as issue_service
from app.services import priority as priority_service
from app.services import verification as verification_service
from app.workers.dispatch import dispatch_verification_task

router = APIRouter(prefix="/authority", tags=["municipal workflows"])


def _verification_out(event: VerificationEvent) -> VerificationEventOut:
    return VerificationEventOut(
        id=event.id,
        issue_id=event.issue_id,
        verification_type=event.verification_type.value,
        outcome=event.outcome.value,
        ai_output=event.ai_output or {},
        notes=event.notes,
        evidence_media_id=event.evidence_media_id,
        decided_by=event.decided_by,
        decided_at=event.decided_at,
        created_at=event.created_at,
    )


@router.post("/issues/{issue_id}/evidence")
async def submit_completion_evidence(
    issue_id: uuid.UUID,
    request: Request,
    file: Annotated[UploadFile, File(description="After-repair evidence")],
    notes: Annotated[str | None, Form(max_length=2000)] = None,
    taken_at: Annotated[datetime | None, Form()] = None,
    latitude: Annotated[float | None, Form()] = None,
    longitude: Annotated[float | None, Form()] = None,
    principal: Principal = Depends(require_staff),
    db: AsyncSession = Depends(get_db),
) -> VerificationEventOut:
    issue = await issue_service.get_issue_for_authority(db, issue_id, principal)
    if (latitude is None) != (longitude is None):
        raise ValidationError("Provide both latitude and longitude or neither")
    if latitude is not None and not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise ValidationError("Evidence coordinates are outside valid WGS84 bounds")
    event = await verification_service.submit_completion_evidence(
        db,
        issue=issue,
        actor=principal,
        data=await file.read(),
        declared_mime=file.content_type,
        filename=file.filename,
        notes=notes,
        taken_at=taken_at,
        lat=latitude,
        lon=longitude,
        request_id=getattr(request.state, "request_id", None),
        ip_hash=request_ip_hash(request),
    )
    await db.refresh(event)
    return _verification_out(event)


@router.post("/issues/{issue_id}/progress-evidence")
async def upload_progress_evidence(
    issue_id: uuid.UUID,
    request: Request,
    file: Annotated[UploadFile, File()],
    note: Annotated[str, Form(min_length=2, max_length=1000)],
    principal: Principal = Depends(require_staff),
    db: AsyncSession = Depends(get_db),
) -> dict:
    issue = await issue_service.get_issue_for_authority(db, issue_id, principal)
    media, event = await verification_service.add_progress_evidence(
        db,
        issue=issue,
        actor=principal,
        data=await file.read(),
        declared_mime=file.content_type,
        filename=file.filename,
        note=note,
        request_id=getattr(request.state, "request_id", None),
        ip_hash=request_ip_hash(request),
    )
    return {
        "media_id": str(media.id),
        "verification_event_id": str(event.id),
        "issue_id": str(issue_id),
        "note": "Progress evidence stored privately; it does not change verification status.",
    }


@router.get("/issues/{issue_id}/verifications", response_model=list[VerificationEventOut])
async def list_verifications(
    issue_id: uuid.UUID,
    principal: Principal = Depends(require_staff),
    db: AsyncSession = Depends(get_db),
) -> list[VerificationEventOut]:
    await issue_service.get_issue_for_authority(db, issue_id, principal)
    events = await verification_service.list_issue_verifications(db, issue_id)
    return [_verification_out(event) for event in events]


@router.post("/verifications/{verification_id}/decide", response_model=VerificationEventOut)
async def decide_verification(
    verification_id: uuid.UUID,
    payload: VerificationDecisionRequest,
    request: Request,
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> VerificationEventOut:
    event = await db.get(VerificationEvent, verification_id)
    if event is None:
        raise NotFoundError("Verification event not found")
    await issue_service.get_issue_for_authority(db, event.issue_id, principal)
    updated = await verification_service.decide_verification(
        db,
        event=event,
        decider=principal,
        outcome=payload.outcome,
        notes=payload.notes,
        request_id=getattr(request.state, "request_id", None),
        ip_hash=request_ip_hash(request),
    )
    return _verification_out(updated)


@router.post("/verifications/{verification_id}/reanalyze", response_model=VerificationEventOut)
async def reanalyze_verification(
    verification_id: uuid.UUID,
    principal: Principal = Depends(require_staff),
    db: AsyncSession = Depends(get_db),
) -> VerificationEventOut:
    event = await db.get(VerificationEvent, verification_id)
    if event is None:
        raise NotFoundError("Verification event not found")
    await issue_service.get_issue_for_authority(db, event.issue_id, principal)
    await dispatch_verification_task(event.id)
    await db.refresh(event)
    return _verification_out(event)


@router.get("/issues/{issue_id}/priority", response_model=PriorityOut)
async def get_priority(
    issue_id: uuid.UUID,
    persist: bool = Query(False),
    principal: Principal = Depends(require_staff),
    db: AsyncSession = Depends(get_db),
) -> PriorityOut:
    issue = await issue_service.get_issue_for_authority(db, issue_id, principal)
    result = await priority_service.refresh_priority(db, issue, persist=persist)
    return PriorityOut(
        issue_id=issue.id,
        priority_score=result["priority_score"],
        computed_score=result["computed_score"],
        breakdown=result["breakdown"],
        main_factors=result["main_factors"],
        missing_evidence=result["missing_evidence"],
        recommended_action=result["recommended_action"],
        manual_override=result["manual_override"],
        formula_version=result["formula_version"],
        assumptions=result["assumptions"],
        weights=result["weights"],
    )


@router.post("/issues/{issue_id}/priority/override", response_model=PriorityOut)
async def override_priority(
    issue_id: uuid.UUID,
    payload: PriorityOverrideRequest,
    request: Request,
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> PriorityOut:
    issue = await issue_service.get_issue_for_authority(db, issue_id, principal)
    await priority_service.override_priority(
        db,
        issue=issue,
        score=payload.score,
        reason=payload.reason,
        admin=principal,
        request_id=getattr(request.state, "request_id", None),
    )
    result = await priority_service.compute_priority(db, issue)
    return PriorityOut(
        issue_id=issue.id,
        priority_score=result["priority_score"],
        computed_score=result["computed_score"],
        breakdown=result["breakdown"],
        main_factors=result["main_factors"],
        missing_evidence=result["missing_evidence"],
        recommended_action=result["recommended_action"],
        manual_override=result["manual_override"],
        formula_version=result["formula_version"],
        assumptions=result["assumptions"],
        weights=result["weights"],
    )


@router.post("/issues/{issue_id}/request-info")
async def request_information(
    issue_id: uuid.UUID,
    payload: RequestInfoRequest,
    request: Request,
    principal: Principal = Depends(require_staff),
    db: AsyncSession = Depends(get_db),
) -> dict:
    issue = await issue_service.get_issue_for_authority(db, issue_id, principal)
    comment = await issue_service.request_information(
        db,
        issue=issue,
        author=principal,
        message=payload.message,
        request_id=getattr(request.state, "request_id", None),
    )
    return {"comment_id": str(comment.id), "issue_id": str(issue_id), "notified_reporters": True}


@router.get("/sla-summary")
async def sla_summary(
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await analytics_service.sla_summary(db, principal)


@router.post("/issues/{issue_id}/edge-links/{link_id}/decision")
async def decide_edge_link(
    issue_id: uuid.UUID,
    link_id: uuid.UUID,
    payload: EdgeLinkDecisionRequest,
    request: Request,
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    issue = await issue_service.get_issue_for_authority(db, issue_id, principal)
    link = await issue_service.decide_issue_edge_link(
        db,
        issue=issue,
        link_id=link_id,
        admin=principal,
        confirm=payload.confirm,
        notes=payload.notes,
        request_id=getattr(request.state, "request_id", None),
    )
    return {
        "link_id": str(link.id),
        "issue_id": str(issue_id),
        "edge_id": str(link.edge_id),
        "match_status": link.match_status.value,
        "note": "Only CONFIRMED links affect pedestrian routing.",
    }


@router.patch("/issues/{issue_id}")
async def update_issue_attributes(
    issue_id: uuid.UUID,
    payload: IssueAttributeUpdate,
    request: Request,
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    issue = await issue_service.get_issue_for_authority(db, issue_id, principal)
    updated = await issue_service.update_issue_attributes(
        db,
        issue=issue,
        admin=principal,
        severity=payload.severity,
        location=payload.location,
        address_text=payload.address_text,
        title=payload.title,
        description=payload.description,
        reason=payload.reason,
        request_id=getattr(request.state, "request_id", None),
        ip_hash=request_ip_hash(request),
    )
    serialized = await issue_service.serialize_authority_issue(db, updated, principal, detail=False)
    return serialized.model_dump(mode="json")
