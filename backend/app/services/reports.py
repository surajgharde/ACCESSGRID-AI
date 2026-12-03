"""Citizen report lifecycle, AI draft correction and confirmation."""

from __future__ import annotations

import hashlib
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import AnalysisRequest, GeminiGateway, MediaPayload
from app.ai.schemas import AIAnalysisOutput, ObservedIssue
from app.core.config import get_settings
from app.core.deps import Principal
from app.core.errors import AIUnavailableError, AppError, ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.models.enums import (
    AIMode,
    AnalysisStatus,
    IssueStatus,
    LinkType,
    NotificationType,
    ReportStatus,
    RoleCode,
)
from app.models.reporting import (
    AIAnalysisRun,
    Issue,
    IssueConfirmation,
    IssueReportLink,
    Report,
    ReportMedia,
)
from app.repositories.geo import ensure_issue_edge_links
from app.schemas.common import GeoPoint
from app.schemas.reports import (
    AnalysisRunOut,
    ConfirmReportRequest,
    DraftObservationUpdate,
    DraftOut,
    DraftUpdateRequest,
    MediaOut,
    ReportCreate,
    ReportOut,
    ReportUpdate,
)
from app.services.audit import record_audit
from app.services.dedup import find_duplicate_candidates, merge_is_ambiguous
from app.services.events import publish_public_event
from app.services.geo import lat_expr, lon_expr, resolve_location
from app.services.issues import create_issue_from_report
from app.services.knowledge import search_knowledge
from app.services.media import attach_media_ids, list_report_media
from app.services.outbox import build_payload, enqueue_outbox, schedule_outbox_dispatch
from app.services.routing_rules import resolve_department
from app.services.storage import get_storage
from app.workers.dispatch import dispatch_analysis_task

logger = logging.getLogger(__name__)

EDITABLE_STATUSES = {ReportStatus.DRAFT, ReportStatus.AI_FAILED}
DRAFT_DISCLAIMERS = [
    "AI-generated observations are unverified. Review and correct them before confirming.",
    "AI confidence labels are qualitative, not calibrated probabilities.",
    "Coordinates come only from your supplied location, never from the image.",
]


async def _report_coords(db: AsyncSession, report_id: uuid.UUID) -> GeoPoint | None:
    row = (
        await db.execute(
            select(lat_expr(Report.location), lon_expr(Report.location)).where(Report.id == report_id)
        )
    ).first()
    if row is None or row[0] is None:
        return None
    return GeoPoint(lat=float(row[0]), lon=float(row[1]))


async def _latest_run(db: AsyncSession, report_id: uuid.UUID) -> AIAnalysisRun | None:
    return (
        await db.execute(
            select(AIAnalysisRun)
            .where(AIAnalysisRun.report_id == report_id)
            .order_by(AIAnalysisRun.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


async def serialize_report(
    db: AsyncSession,
    report: Report,
    *,
    include_reporter: bool = False,
    include_detail: bool = True,
) -> ReportOut:
    coords = await _report_coords(db, report.id)
    media_rows = await list_report_media(db, report.id)
    latest = await _latest_run(db, report.id) if include_detail else None
    structured = (latest.structured_output or {}) if latest else {}
    meta = structured.get("meta") or {}
    reporter = None
    if include_reporter:
        from app.models.identity import User

        user = await db.get(User, report.citizen_id)
        if user:
            reporter = {
                "id": user.id,
                "full_name": user.full_name,
                "email": user.email,
            }
    return ReportOut(
        id=report.id,
        status=report.status,
        title=report.title,
        description=report.description,
        language=report.language,
        location=coords,
        address_text=report.address_text,
        gps_consent=report.gps_consent,
        city_id=report.city_id,
        ward_id=report.ward_id,
        jurisdiction_id=report.jurisdiction_id,
        submitted_at=report.submitted_at,
        citizen_confirmed_at=report.citizen_confirmed_at,
        is_demo=report.is_demo,
        created_at=report.created_at,
        updated_at=report.updated_at,
        media=[MediaOut.model_validate(item) for item in media_rows],
        latest_analysis=AnalysisRunOut.model_validate(latest) if latest else None,
        duplicate_candidates=meta.get("duplicate_candidates", []),
        routing=meta.get("routing"),
        reporter=reporter,
    )


async def create_report(
    db: AsyncSession,
    *,
    principal: Principal,
    payload: ReportCreate,
    request_id: str | None,
    ip_hash: str | None,
) -> Report:
    city_id = ward_id = jurisdiction_id = None
    if payload.location is not None:
        resolved = await resolve_location(db, payload.location)
        if resolved is None:
            raise ValidationError(
                "The selected location is outside configured municipal boundaries",
                code="LOCATION_UNVERIFIED",
                details={"remediation": "Select a location inside a supported city boundary"},
            )
        city_id = resolved.city_id
        ward_id = resolved.ward_id
        jurisdiction_id = resolved.jurisdiction_id
    report = Report(
        citizen_id=principal.id,
        status=ReportStatus.DRAFT,
        title=payload.title,
        description=payload.description,
        language=payload.language,
        location=payload.location.to_ewkt() if payload.location else None,
        address_text=payload.address_text,
        gps_consent=payload.gps_consent,
        city_id=city_id,
        ward_id=ward_id,
        jurisdiction_id=jurisdiction_id,
        attributes=payload.attributes,
        is_demo=principal.is_demo,
    )
    db.add(report)
    await db.flush()
    if payload.media_ids:
        await attach_media_ids(db, report=report, media_ids=payload.media_ids, principal=principal)
    await record_audit(
        db,
        action="REPORT_CREATED",
        entity_type="report",
        entity_id=report.id,
        actor_user_id=principal.id,
        after={
            "status": report.status.value,
            "city_id": str(city_id) if city_id else None,
            "has_location": payload.location is not None,
        },
        request_id=request_id,
        ip_hash=ip_hash,
    )
    await db.commit()
    await db.refresh(report)
    return report


async def update_report(
    db: AsyncSession,
    *,
    report: Report,
    principal: Principal,
    payload: ReportUpdate,
    request_id: str | None,
    ip_hash: str | None,
) -> Report:
    if report.citizen_id != principal.id:
        raise NotFoundError("Report not found")
    if report.status not in EDITABLE_STATUSES:
        raise ValidationError(
            "This report can no longer be edited", code="REPORT_NOT_EDITABLE"
        )
    before = {
        "title": report.title,
        "description": report.description,
        "language": report.language,
        "status": report.status.value,
    }
    if payload.title is not None:
        report.title = payload.title
    if payload.description is not None:
        report.description = payload.description
    if payload.language is not None:
        report.language = payload.language
    if payload.address_text is not None:
        report.address_text = payload.address_text
    if payload.gps_consent is not None:
        report.gps_consent = payload.gps_consent
    if payload.location is not None:
        resolved = await resolve_location(db, payload.location)
        if resolved is None:
            raise ValidationError(
                "The selected location is outside configured municipal boundaries",
                code="LOCATION_UNVERIFIED",
            )
        report.location = payload.location.to_ewkt()
        report.city_id = resolved.city_id
        report.ward_id = resolved.ward_id
        report.jurisdiction_id = resolved.jurisdiction_id
    if payload.media_ids:
        await attach_media_ids(db, report=report, media_ids=payload.media_ids, principal=principal)
    await record_audit(
        db,
        action="REPORT_UPDATED",
        entity_type="report",
        entity_id=report.id,
        actor_user_id=principal.id,
        before=before,
        after={"title": report.title, "description": report.description},
        request_id=request_id,
        ip_hash=ip_hash,
    )
    await db.commit()
    await db.refresh(report)
    return report


async def submit_report(
    db: AsyncSession,
    *,
    report: Report,
    principal: Principal,
    request_id: str | None,
    ip_hash: str | None,
) -> AIAnalysisRun | None:
    if report.citizen_id != principal.id:
        raise NotFoundError("Report not found")
    if report.status not in EDITABLE_STATUSES:
        raise ConflictError("Report has already been submitted", code="REPORT_ALREADY_SUBMITTED")
    if not report.description or len(report.description.strip()) < 10:
        raise ValidationError("Add a short description before submitting", code="DESCRIPTION_REQUIRED")
    coords = await _report_coords(db, report.id)
    if coords is None:
        raise ValidationError(
            "A verified location is required. Select the location manually if GPS is unavailable.",
            code="LOCATION_REQUIRED",
        )
    resolved = await resolve_location(db, coords)
    if resolved is None:
        raise ValidationError(
            "The report location is outside configured municipal boundaries",
            code="LOCATION_UNVERIFIED",
        )
    report.city_id = resolved.city_id
    report.ward_id = resolved.ward_id
    report.jurisdiction_id = resolved.jurisdiction_id
    report.status = ReportStatus.SUBMITTED
    report.submitted_at = datetime.now(timezone.utc)
    await record_audit(
        db,
        action="REPORT_SUBMITTED",
        entity_type="report",
        entity_id=report.id,
        actor_user_id=principal.id,
        after={"status": report.status.value, "city_id": str(resolved.city_id)},
        request_id=request_id,
        ip_hash=ip_hash,
    )
    await db.commit()
    await db.refresh(report)
    return await start_analysis(
        db,
        report=report,
        actor=principal,
        request_id=request_id,
        ip_hash=ip_hash,
    )


async def start_analysis(
    db: AsyncSession,
    *,
    report: Report,
    actor: Principal,
    request_id: str | None,
    ip_hash: str | None,
) -> AIAnalysisRun | None:
    settings = get_settings()
    locked = (
        await db.execute(select(Report).where(Report.id == report.id).with_for_update())
    ).scalar_one()
    if locked.status not in {ReportStatus.SUBMITTED, ReportStatus.AI_FAILED}:
        raise ConflictError(
            "AI analysis is not available for this report status",
            code="ANALYSIS_NOT_AVAILABLE",
        )
    active = await db.scalar(
        select(AIAnalysisRun).where(
            AIAnalysisRun.report_id == report.id,
            AIAnalysisRun.status.in_([AnalysisStatus.PENDING, AnalysisStatus.RUNNING]),
        )
    )
    if active is not None:
        return active
    attempt = int(
        await db.scalar(
            select(func.count(AIAnalysisRun.id)).where(AIAnalysisRun.report_id == report.id)
        )
        or 0
    ) + 1
    run = AIAnalysisRun(
        report_id=report.id,
        status=AnalysisStatus.PENDING,
        mode=settings.ai_mode,
        model=settings.gemini_multimodal_model if settings.ai_mode == "real" else "deterministic-test-fixture",
        prompt_version="v1",
        attempt=attempt,
        idempotency_key=f"report:{report.id}:analysis:{attempt}",
        request_payload={
            "language": report.language,
            "has_media": bool(await list_report_media(db, report.id)),
        },
    )
    db.add(run)
    locked.status = ReportStatus.SUBMITTED
    await db.flush()
    await record_audit(
        db,
        action="AI_ANALYSIS_QUEUED",
        entity_type="ai_analysis_run",
        entity_id=run.id,
        actor_user_id=actor.id,
        after={"report_id": str(report.id), "mode": settings.ai_mode, "attempt": attempt},
        request_id=request_id,
        ip_hash=ip_hash,
    )
    await db.commit()
    await db.refresh(run)
    await dispatch_analysis_task(report.id, run.id)
    await db.refresh(run)
    return run


async def retry_analysis(
    db: AsyncSession,
    *,
    report: Report,
    actor: Principal,
    request_id: str | None,
    ip_hash: str | None,
) -> AIAnalysisRun | None:
    if report.citizen_id != actor.id:
        raise NotFoundError("Report not found")
    if report.status != ReportStatus.AI_FAILED:
        raise ConflictError(
            "Analysis can only be retried after a visible failure", code="ANALYSIS_NOT_FAILED"
        )
    report.status = ReportStatus.AI_FAILED
    await db.commit()
    return await start_analysis(db, report=report, actor=actor, request_id=request_id, ip_hash=ip_hash)


async def run_report_analysis(report_id: uuid.UUID, run_id: uuid.UUID) -> AIAnalysisRun:
    """Execute analysis. Errors are persisted and surfaced; never faked."""
    from app.db.session import get_session_factory

    settings = get_settings()
    factory = get_session_factory()
    async with factory() as db:
        run = await db.get(AIAnalysisRun, run_id, with_for_update=True)
        report = await db.get(Report, report_id)
        if run is None or report is None:
            raise NotFoundError("Analysis run not found")
        if run.status != AnalysisStatus.PENDING:
            # Duplicate deliveries must not restart running or completed attempts.
            # User retries create a new PENDING run.
            return run
        run.status = AnalysisStatus.RUNNING
        run.started_at = datetime.now(timezone.utc)
        report.status = ReportStatus.AI_PROCESSING
        await db.commit()
        await db.refresh(run)
        await db.refresh(report)
        started = datetime.now(timezone.utc)
        try:
            media_rows = await list_report_media(db, report.id)
            media_payloads: list[MediaPayload] = []
            if settings.ai_mode == "real":
                storage = get_storage()
                total_bytes = 0
                for item in media_rows[: settings.ai_max_media_files]:
                    data = await storage.get_bytes(item.storage_key)
                    total_bytes += len(data)
                    if total_bytes > 60 * 1024 * 1024:
                        raise ValidationError(
                            "Combined media is too large for one AI request",
                            code="MEDIA_BUNDLE_TOO_LARGE",
                        )
                    media_payloads.append(
                        MediaPayload(
                            media_id=str(item.id),
                            mime_type=item.mime_type,
                            data=data,
                            media_type=item.media_type.value,
                            filename=item.original_filename,
                        )
                    )
            rag = await search_knowledge(
                db,
                report.description or "municipal infrastructure",
                limit=4,
                include_demo=not settings.is_production,
            )
            gateway = GeminiGateway(settings)
            invocation = await gateway.analyze_report(
                AnalysisRequest(
                    description=report.description or "",
                    language=report.language,
                    address=report.address_text,
                    media=media_payloads,
                    rag_context=rag.to_context(),
                )
            )
            analysis: AIAnalysisOutput = invocation.parsed
            primary = analysis.observations[analysis.primary_observation_index]
            report.attributes = {
                **(report.attributes or {}),
                "proposed_category": primary.category.value,
                "proposed_subcategory": primary.subcategory,
            }
            try:
                embedding_result = await gateway.embed_texts(
                    [primary.description or report.description or ""],
                    task_type="RETRIEVAL_DOCUMENT",
                )
                vec = embedding_result.vectors[0]
                report.embedding = vec
                embedding_mode = embedding_result.mode
            except Exception as exc:  # noqa: BLE001
                logger.warning("report_embedding_failed", extra={"error": str(exc)[:300]})
                embedding_mode = "unavailable"
            duplicates = await find_duplicate_candidates(db, report)
            routing = await resolve_department(
                db,
                city_id=report.city_id,
                jurisdiction_id=report.jurisdiction_id,
                category=primary.category.value,
                subcategory=primary.subcategory,
            )
            meta = {
                "duplicate_candidates": [candidate.to_dict() for candidate in duplicates],
                "duplicate_merge_ambiguous": merge_is_ambiguous(duplicates),
                "routing": {
                    "department_id": str(routing.department_id) if routing.department_id else None,
                    "department_name": routing.department_name,
                    "rule_id": str(routing.rule_id) if routing.rule_id else None,
                    "manual_review_required": routing.manual_review_required,
                    "reason": routing.reason,
                },
                "rag": {
                    "evidence_status": rag.evidence_status,
                    "note": rag.note,
                    "citations": [
                        {
                            "document_id": str(item.document.id),
                            "title": item.document.title,
                            "publisher": item.document.publisher,
                            "source_url": item.document.source_url,
                            "provenance": item.document.provenance.value,
                            "score": item.score,
                        }
                        for item in rag.chunks
                    ],
                },
                "embedding_mode": embedding_mode,
                "fixture_notice": (
                    "AI_MODE is not 'real'. Output is a deterministic fixture and is clearly labelled."
                    if invocation.mode != "real"
                    else None
                ),
            }
            finished = datetime.now(timezone.utc)
            run.status = AnalysisStatus.SUCCEEDED
            run.finished_at = finished
            run.duration_ms = int((finished - started).total_seconds() * 1000)
            run.tokens_input = invocation.tokens_input
            run.tokens_output = invocation.tokens_output
            run.raw_response = invocation.raw_text[:20000]
            run.model = invocation.model
            run.mode = invocation.mode
            run.structured_output = {
                "analysis": analysis.model_dump(mode="json"),
                "meta": meta,
            }
            report.status = ReportStatus.PENDING_CITIZEN_CONFIRMATION
            if not report.title:
                report.title = primary.title
            event = await enqueue_outbox(
                db,
                event_type="report.ai_analysis_complete",
                aggregate_type="report",
                aggregate_id=report.id,
                idempotency_key=f"report:{report.id}:analysis_complete:{run.id}",
                payload=build_payload(
                    notification_type=NotificationType.AI_ANALYSIS_COMPLETE,
                    title="AI analysis ready for review",
                    body="Review and confirm the AI-assisted complaint draft for your report.",
                    link=f"/reports/{report.id}",
                    recipients=[report.citizen_id],
                ),
            )
            await record_audit(
                db,
                action="AI_ANALYSIS_SUCCEEDED",
                entity_type="ai_analysis_run",
                entity_id=run.id,
                actor_user_id=report.citizen_id,
                after={
                    "report_id": str(report.id),
                    "mode": invocation.mode,
                    "duration_ms": run.duration_ms,
                    "duplicates": len(duplicates),
                },
            )
            await db.commit()
            if event:
                await schedule_outbox_dispatch([event.id])
            await db.refresh(run)
            return run
        except Exception as exc:  # noqa: BLE001
            logger.exception("ai_analysis_failed")
            run.status = AnalysisStatus.FAILED
            run.finished_at = datetime.now(timezone.utc)
            run.duration_ms = int(
                (run.finished_at - (run.started_at or run.finished_at)).total_seconds() * 1000
            )
            if isinstance(exc, AppError):
                run.error_code = exc.code
                run.error_message = exc.message
            else:
                run.error_code = "AI_ERROR"
                run.error_message = str(exc)[:1000]
            report.status = ReportStatus.AI_FAILED
            await record_audit(
                db,
                action="AI_ANALYSIS_FAILED",
                entity_type="ai_analysis_run",
                entity_id=run.id,
                actor_user_id=report.citizen_id,
                after={"report_id": str(report.id), "error": run.error_message},
            )
            await db.commit()
            raise


async def get_report_with_access(
    db: AsyncSession, report_id: uuid.UUID, principal: Principal | None
) -> Report:
    report = await db.get(Report, report_id)
    if report is None:
        raise NotFoundError("Report not found")
    if principal is None:
        raise NotFoundError("Report not found")
    if report.citizen_id == principal.id or principal.is_platform_admin:
        return report
    if principal.is_staff and report.city_id is not None and report.city_id == principal.city_id:
        return report
    raise NotFoundError("Report not found")


async def list_my_reports(
    db: AsyncSession, principal: Principal, *, page: int, page_size: int, status: ReportStatus | None = None
) -> tuple[list[Report], int]:
    conditions = [Report.citizen_id == principal.id]
    if status:
        conditions.append(Report.status == status)
    total = await db.scalar(select(func.count(Report.id)).where(*conditions))
    rows = (
        await db.execute(
            select(Report)
            .where(*conditions)
            .order_by(Report.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    return list(rows), int(total or 0)


async def get_draft(db: AsyncSession, report: Report) -> DraftOut:
    run = await _latest_run(db, report.id)
    if run is None:
        return DraftOut(
            report_id=report.id,
            report_status=report.status,
            analysis_run_id=None,
            analysis_status=None,
            draft=None,
            disclaimers=DRAFT_DISCLAIMERS,
        )
    structured = run.structured_output or {}
    analysis_data = structured.get("analysis")
    meta = structured.get("meta") or {}
    draft = AIAnalysisOutput.model_validate(analysis_data) if analysis_data else None
    return DraftOut(
        report_id=report.id,
        report_status=report.status,
        analysis_run_id=run.id,
        analysis_status=run.status,
        mode=run.mode,
        draft=draft,
        citizen_corrections=meta.get("citizen_corrections"),
        duplicate_candidates=meta.get("duplicate_candidates", []),
        routing=meta.get("routing"),
        requires_human_review=draft.overall_requires_human_review if draft else True,
        disclaimers=DRAFT_DISCLAIMERS
        + ([meta["fixture_notice"]] if meta.get("fixture_notice") else []),
    )


async def update_draft(
    db: AsyncSession,
    *,
    report: Report,
    principal: Principal,
    payload: DraftUpdateRequest,
    request_id: str | None,
) -> DraftOut:
    if report.citizen_id != principal.id:
        raise NotFoundError("Report not found")
    if report.status != ReportStatus.PENDING_CITIZEN_CONFIRMATION:
        raise ValidationError("Draft can only be corrected before confirmation", code="DRAFT_NOT_EDITABLE")
    run = (
        await db.execute(
            select(AIAnalysisRun)
            .where(
                AIAnalysisRun.report_id == report.id,
                AIAnalysisRun.status == AnalysisStatus.SUCCEEDED,
            )
            .order_by(AIAnalysisRun.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if run is None or not (run.structured_output or {}).get("analysis"):
        raise NotFoundError("AI draft not found")
    structured = dict(run.structured_output)
    analysis = AIAnalysisOutput.model_validate(structured["analysis"])
    observations = [obs.model_dump(mode="json") for obs in analysis.observations]
    for update in payload.observations:
        if update.index >= len(observations):
            raise ValidationError(f"Observation index {update.index} is out of range")
        observation = observations[update.index]
        changes = update.model_dump(exclude_unset=True, exclude={"index"})
        observation.update(changes)
        validated = ObservedIssue.model_validate(observation)
        observations[update.index] = validated.model_dump(mode="json")
    primary_index = (
        payload.primary_observation_index
        if payload.primary_observation_index is not None
        else analysis.primary_observation_index
    )
    rebuilt = AIAnalysisOutput.model_validate(
        {
            **analysis.model_dump(mode="json"),
            "observations": observations,
            "primary_observation_index": primary_index,
        }
    )
    meta = dict(structured.get("meta") or {})
    corrections = list(meta.get("citizen_corrections") or [])
    corrections.append(
        {
            "at": datetime.now(timezone.utc).isoformat(),
            "changes": [u.model_dump(mode="json", exclude={"index"}) for u in payload.observations],
        }
    )
    meta["citizen_corrections"] = corrections
    primary = rebuilt.observations[rebuilt.primary_observation_index]
    gateway = GeminiGateway(get_settings())
    try:
        embedding = await gateway.embed_texts(
            [primary.description or report.description or ""], task_type="RETRIEVAL_DOCUMENT"
        )
        report.embedding = embedding.vectors[0]
    except Exception as exc:  # noqa: BLE001
        logger.info("draft_embedding_unavailable", extra={"error": str(exc)[:200]})
    report.attributes = {
        **(report.attributes or {}),
        "proposed_category": primary.category.value,
        "proposed_subcategory": primary.subcategory,
    }
    duplicates = await find_duplicate_candidates(db, report)
    meta["duplicate_candidates"] = [candidate.to_dict() for candidate in duplicates]
    meta["duplicate_merge_ambiguous"] = merge_is_ambiguous(duplicates)
    routing = await resolve_department(
        db,
        city_id=report.city_id,
        jurisdiction_id=report.jurisdiction_id,
        category=primary.category.value,
        subcategory=primary.subcategory,
    )
    meta["routing"] = {
        "department_id": str(routing.department_id) if routing.department_id else None,
        "department_name": routing.department_name,
        "rule_id": str(routing.rule_id) if routing.rule_id else None,
        "manual_review_required": routing.manual_review_required,
        "reason": routing.reason,
    }
    run.structured_output = {
        "analysis": rebuilt.model_dump(mode="json"),
        "meta": meta,
    }
    await record_audit(
        db,
        action="AI_DRAFT_CORRECTED",
        entity_type="ai_analysis_run",
        entity_id=run.id,
        actor_user_id=principal.id,
        after={"report_id": str(report.id), "corrections": len(corrections)},
        request_id=request_id,
    )
    await db.commit()
    return await get_draft(db, report)


async def get_duplicate_candidates(
    db: AsyncSession, report: Report
) -> list[dict[str, Any]]:
    candidates = await find_duplicate_candidates(db, report)
    return [candidate.to_dict() for candidate in candidates]


async def confirm_report(
    db: AsyncSession,
    *,
    report: Report,
    principal: Principal,
    payload: ConfirmReportRequest,
    request_id: str | None,
    ip_hash: str | None,
) -> tuple[Report, Issue | None]:
    if report.citizen_id != principal.id:
        raise NotFoundError("Report not found")
    run = (
        await db.execute(
            select(AIAnalysisRun)
            .where(
                AIAnalysisRun.report_id == report.id,
                AIAnalysisRun.status == AnalysisStatus.SUCCEEDED,
            )
            .order_by(AIAnalysisRun.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if run is None:
        raise ValidationError("AI analysis must complete before confirmation", code="ANALYSIS_REQUIRED")
    if report.status != ReportStatus.PENDING_CITIZEN_CONFIRMATION:
        raise ConflictError("Report is not awaiting confirmation", code="CONFIRMATION_NOT_ALLOWED")
    if not payload.accept:
        report.status = ReportStatus.REJECTED
        report.moderation_note = payload.note or "Withdrawn by citizen"
        await record_audit(
            db,
            action="REPORT_WITHDRAWN",
            entity_type="report",
            entity_id=report.id,
            actor_user_id=principal.id,
            after={"status": report.status.value},
            notes=payload.note,
            request_id=request_id,
            ip_hash=ip_hash,
        )
        await db.commit()
        return report, None
    if payload.duplicate_issue_id is not None:
        issue = await db.get(Issue, payload.duplicate_issue_id)
        if issue is None or not issue.is_public or issue.status not in {
            IssueStatus.PUBLISHED,
            IssueStatus.ASSIGNED,
            IssueStatus.ACKNOWLEDGED,
            IssueStatus.IN_PROGRESS,
            IssueStatus.VERIFICATION_PENDING,
            IssueStatus.REOPENED,
        }:
            raise ValidationError(
                "Duplicate candidate is not an active public issue",
                code="INVALID_DUPLICATE_CANDIDATE",
            )
        existing_link = await db.scalar(
            select(IssueReportLink).where(
                IssueReportLink.report_id == report.id, IssueReportLink.issue_id == issue.id
            )
        )
        if existing_link is None:
            db.add(
                IssueReportLink(
                    issue_id=issue.id,
                    report_id=report.id,
                    link_type=LinkType.DUPLICATE,
                    linked_by=principal.id,
                    notes="Citizen confirmed duplicate during report review",
                )
            )
            issue.report_count += 1
            already_confirmed = await db.scalar(
                select(IssueConfirmation.id).where(
                    IssueConfirmation.issue_id == issue.id,
                    IssueConfirmation.user_id == principal.id,
                )
            )
            if already_confirmed is None:
                db.add(IssueConfirmation(issue_id=issue.id, user_id=principal.id))
                issue.confirmation_count += 1
        report.status = ReportStatus.CONSOLIDATED
        report.citizen_confirmed_at = datetime.now(timezone.utc)
        await record_audit(
            db,
            action="REPORT_LINKED_AS_DUPLICATE",
            entity_type="report",
            entity_id=report.id,
            actor_user_id=principal.id,
            after={"issue_id": str(issue.id), "issue_ref": issue.public_reference},
            request_id=request_id,
            ip_hash=ip_hash,
        )
        event = await enqueue_outbox(
            db,
            event_type="issue.confirmed",
            aggregate_type="issue",
            aggregate_id=issue.id,
            idempotency_key=f"issue:{issue.id}:report_duplicate:{report.id}",
            payload=build_payload(
                notification_type=NotificationType.DUPLICATE_LINKED,
                title="Report linked to an existing issue",
                body=f"Your report was linked to {issue.public_reference} as additional evidence.",
                link=f"/issues/{issue.id}",
                recipients=[principal.id],
                public_event={
                    "type": "issue.confirmed",
                    "data": {
                        "event": "issue.confirmed",
                        "issue_id": str(issue.id),
                        "public_reference": issue.public_reference,
                        "confirmation_count": issue.confirmation_count,
                        "status": issue.status.value,
                    },
                },
            ),
        )
        await db.commit()
        if event:
            await schedule_outbox_dispatch([event.id])
        await db.refresh(report)
        return report, issue
    issue = await create_issue_from_report(
        db,
        report=report,
        run=run,
        citizen=principal,
        request_id=request_id,
        ip_hash=ip_hash,
    )
    await db.commit()
    await db.refresh(report)
    await db.refresh(issue)
    return report, issue
