"""Proof-of-access verification: evidence submission, AI comparison, human decision."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import GeminiGateway, MediaPayload
from app.core.config import get_settings
from app.core.deps import Principal, ensure_city_scope
from app.core.errors import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.models.enums import (
    AssignmentStatus,
    IssueStatus,
    MediaType,
    PublicMediaStatus,
    VerificationOutcome,
    VerificationType,
)
from app.models.geospatial import GraphEdge, IssueEdgeLink
from app.models.reporting import (
    Issue,
    IssueReportLink,
    Report,
    ReportMedia,
    VerificationEvent,
)
from app.services.audit import record_audit
from app.services.geo import lat_expr, lon_expr
from app.services.issues import transition_issue, utcnow
from app.services.storage import get_storage, make_storage_key, sniff_and_validate
from app.workers.dispatch import dispatch_verification_task

logger = logging.getLogger(__name__)


async def _store_officer_media(
    db: AsyncSession,
    *,
    actor: Principal,
    data: bytes,
    declared_mime: str | None,
    filename: str | None,
) -> ReportMedia:
    settings = get_settings()
    validated = sniff_and_validate(data, declared_mime, settings)
    key = make_storage_key(None, validated.extension, kind="verification")
    await get_storage().put(key, validated.data, validated.mime_type, public=False)
    media = ReportMedia(
        report_id=None,
        uploader_id=actor.id,
        media_type=validated.media_type,
        mime_type=validated.mime_type,
        original_filename=(filename or "")[:255] or None,
        storage_key=key,
        size_bytes=len(validated.data),
        sha256=validated.sha256,
        perceptual_hash=validated.perceptual_hash,
        media_metadata={"width": validated.width, "height": validated.height},
        public_status=PublicMediaStatus.PRIVATE,
    )
    db.add(media)
    await db.flush()
    return media


async def _latest_verification(db: AsyncSession, issue_id: uuid.UUID) -> VerificationEvent | None:
    return (
        await db.execute(
            select(VerificationEvent)
            .where(VerificationEvent.issue_id == issue_id)
            .order_by(VerificationEvent.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


async def submit_completion_evidence(
    db: AsyncSession,
    *,
    issue: Issue,
    actor: Principal,
    data: bytes,
    declared_mime: str | None,
    filename: str | None,
    notes: str | None,
    taken_at: datetime | None,
    lat: float | None,
    lon: float | None,
    request_id: str | None,
    ip_hash: str | None,
) -> VerificationEvent:
    ensure_city_scope(actor, issue.city_id)
    if not (actor.is_platform_admin or actor.is_municipal_admin or actor.is_officer):
        raise ForbiddenError("Only municipal staff can submit repair evidence")
    if actor.is_officer and not actor.is_municipal_admin and not actor.is_platform_admin:
        from app.models.reporting import IssueAssignment

        assignment = (
            await db.execute(
                select(IssueAssignment).where(
                    IssueAssignment.issue_id == issue.id,
                    IssueAssignment.officer_id == actor.officer.id,
                    IssueAssignment.status.in_(
                        [AssignmentStatus.PENDING, AssignmentStatus.ACCEPTED]
                    ),
                )
            )
        ).scalar_one_or_none()
        if assignment is None:
            raise ForbiddenError("Only the assigned officer can submit completion evidence")
    latest = await _latest_verification(db, issue.id)
    if issue.status.value != "IN_PROGRESS":
        if not (
            issue.status.value == "VERIFICATION_PENDING"
            and latest is not None
            and latest.outcome == VerificationOutcome.INSUFFICIENT_EVIDENCE
        ):
            raise ValidationError(
                "Completion evidence can be submitted when work is in progress or after insufficient-evidence feedback",
                code="EVIDENCE_STAGE_INVALID",
            )
    evidence_validation = {
        "location_status": "NOT_PROVIDED",
        "distance_to_issue_m": None,
        "evidence_age_days": None,
    }
    if lat is not None and lon is not None:
        from app.routing.engine import haversine_m
        from app.services.geo import lat_expr, lon_expr

        row = (
            await db.execute(
                select(lat_expr(Issue.location), lon_expr(Issue.location)).where(Issue.id == issue.id)
            )
        ).first()
        if row is None or row[0] is None:
            evidence_validation["location_status"] = "ISSUE_LOCATION_UNKNOWN"
        else:
            distance = haversine_m(float(row[0]), float(row[1]), lat, lon)
            if distance > 500:
                raise ValidationError(
                    "Completion evidence location is more than 500 m from the issue location",
                    code="EVIDENCE_LOCATION_MISMATCH",
                    details={"distance_m": round(distance, 1)},
                )
            evidence_validation = {
                "location_status": "WITHIN_ISSUE_RADIUS",
                "distance_to_issue_m": round(distance, 1),
                "evidence_age_days": None,
            }
    if taken_at is not None:
        normalized = taken_at if taken_at.tzinfo else taken_at.replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        if normalized > now + timedelta(minutes=5):
            raise ValidationError("Evidence timestamp is in the future", code="EVIDENCE_TIMESTAMP_INVALID")
        evidence_validation["evidence_age_days"] = max(0, (now - normalized).days)
    media = await _store_officer_media(
        db, actor=actor, data=data, declared_mime=declared_mime, filename=filename
    )
    event = VerificationEvent(
        issue_id=issue.id,
        verification_type=VerificationType.OFFICER_COMPLETION,
        submitted_by=actor.id,
        evidence_media_id=media.id,
        outcome=VerificationOutcome.PENDING,
        notes=notes,
        evidence_taken_at=taken_at,
        evidence_location=f"SRID=4326;POINT({lon} {lat})" if lat is not None and lon is not None else None,
        ai_output={"evidence_validation": evidence_validation},
    )
    db.add(event)
    await db.flush()
    await record_audit(
        db,
        action="COMPLETION_EVIDENCE_SUBMITTED",
        entity_type="verification_event",
        entity_id=event.id,
        actor_user_id=actor.id,
        after={
            "issue_id": str(issue.id),
            "media_id": str(media.id),
            "taken_at": taken_at.isoformat() if taken_at else None,
        },
        request_id=request_id,
        ip_hash=ip_hash,
    )
    await db.commit()
    if issue.status.value == IssueStatus.IN_PROGRESS.value:
        await transition_issue(
            db,
            issue=issue,
            target=IssueStatus.RESOLUTION_SUBMITTED,
            actor=actor,
            reason=notes or "Completion evidence submitted",
            evidence_media_id=media.id,
            request_id=request_id,
            ip_hash=ip_hash,
        )
        await transition_issue(
            db,
            issue=issue,
            target=IssueStatus.VERIFICATION_PENDING,
            actor=actor,
            reason="Completion evidence entered independent verification",
            evidence_media_id=media.id,
            request_id=request_id,
            ip_hash=ip_hash,
        )
    await dispatch_verification_task(event.id)
    await db.refresh(event)
    return event


async def add_progress_evidence(
    db: AsyncSession,
    *,
    issue: Issue,
    actor: Principal,
    data: bytes,
    declared_mime: str | None,
    filename: str | None,
    note: str,
    request_id: str | None,
    ip_hash: str | None,
) -> tuple[ReportMedia, VerificationEvent]:
    ensure_city_scope(actor, issue.city_id)
    if not (actor.is_platform_admin or actor.is_municipal_admin or actor.is_officer):
        raise ForbiddenError("Only municipal staff can upload progress evidence")
    if issue.status.value not in {"ASSIGNED", "ACKNOWLEDGED", "IN_PROGRESS", "VERIFICATION_PENDING"}:
        raise ValidationError("Progress evidence is not accepted in this status")
    media = await _store_officer_media(
        db, actor=actor, data=data, declared_mime=declared_mime, filename=filename
    )
    event = VerificationEvent(
        issue_id=issue.id,
        verification_type=VerificationType.OFFICER_COMPLETION,
        submitted_by=actor.id,
        evidence_media_id=media.id,
        outcome=VerificationOutcome.PENDING,
        notes=f"PROGRESS EVIDENCE: {note}",
        ai_output={"progress_only": True},
    )
    db.add(event)
    await record_audit(
        db,
        action="PROGRESS_EVIDENCE_UPLOADED",
        entity_type="verification_event",
        entity_id=event.id,
        actor_user_id=actor.id,
        after={"issue_id": str(issue.id), "media_id": str(media.id), "note": note},
        request_id=request_id,
        ip_hash=ip_hash,
    )
    await db.commit()
    await db.refresh(event)
    return media, event


async def _issue_mobility_context(db: AsyncSession, issue: Issue) -> str:
    return (
        f"Issue {issue.public_reference}: {issue.title}. Category {issue.category.value}/"
        f"{issue.subcategory}. Severity {issue.severity.value}. The repair evidence is used only "
        "to suggest an outcome; a human must verify in person."
    )


async def _pick_images(
    db: AsyncSession, issue: Issue, after_media: ReportMedia | None
) -> tuple[MediaPayload | None, MediaPayload | None]:
    storage = get_storage()
    before_media = (
        await db.execute(
            select(ReportMedia)
            .join(IssueReportLink, IssueReportLink.report_id == ReportMedia.report_id)
            .where(
                IssueReportLink.issue_id == issue.id,
                ReportMedia.media_type == MediaType.IMAGE,
            )
            .order_by(ReportMedia.created_at)
            .limit(1)
        )
    ).scalar_one_or_none()
    before = None
    after = None
    try:
        if before_media is not None:
            before = MediaPayload(
                media_id=str(before_media.id),
                mime_type=before_media.mime_type,
                data=await storage.get_bytes(before_media.storage_key),
                media_type=before_media.media_type.value,
                filename=before_media.original_filename,
            )
        if after_media is not None:
            after = MediaPayload(
                media_id=str(after_media.id),
                mime_type=after_media.mime_type,
                data=await storage.get_bytes(after_media.storage_key),
                media_type=after_media.media_type.value,
                filename=after_media.original_filename,
            )
    except Exception as exc:  # noqa: BLE001 - evidence may be missing
        logger.warning("verification_media_load_failed", extra={"error": str(exc)[:300]})
    return before, after


async def run_ai_verification(verification_id: uuid.UUID) -> VerificationEvent:
    from app.db.session import get_session_factory

    factory = get_session_factory()
    async with factory() as db:
        event = await db.get(VerificationEvent, verification_id)
        if event is None:
            raise NotFoundError("Verification event not found")
        if event.outcome not in {VerificationOutcome.PENDING, VerificationOutcome.INSUFFICIENT_EVIDENCE}:
            return event
        issue = await db.get(Issue, event.issue_id)
        if issue is None:
            raise NotFoundError("Issue not found")
        after_media = await db.get(ReportMedia, event.evidence_media_id) if event.evidence_media_id else None
        before, after = await _pick_images(db, issue, after_media)
        gateway = GeminiGateway(get_settings())
        try:
            invocation = await gateway.compare_repair_evidence(
                before=before,
                after=after,
                context=await _issue_mobility_context(db, issue),
                notes=event.notes,
            )
            payload = invocation.parsed.model_dump(mode="json")
            payload["_meta"] = {
                "mode": invocation.mode,
                "model": invocation.model,
                "duration_ms": invocation.duration_ms,
                "tokens_input": invocation.tokens_input,
                "tokens_output": invocation.tokens_output,
                "notice": (
                    "AI comparison is advisory; it cannot certify accessibility and requires human verification."
                ),
            }
            event.ai_output = payload
            event.outcome = VerificationOutcome.PENDING
            await db.commit()
        except Exception as exc:
            logger.exception("verification_ai_failed")
            event.ai_output = {
                "error": str(exc)[:1000],
                "notice": "AI comparison failed and remains retryable. No outcome was auto-certified.",
            }
            await db.commit()
            raise
        await db.refresh(event)
        return event


async def decide_verification(
    db: AsyncSession,
    *,
    event: VerificationEvent,
    decider: Principal,
    outcome: VerificationOutcome,
    notes: str,
    request_id: str | None,
    ip_hash: str | None,
) -> VerificationEvent:
    issue = await db.get(Issue, event.issue_id)
    if issue is None:
        raise NotFoundError("Issue not found")
    ensure_city_scope(decider, issue.city_id)
    if not (decider.is_platform_admin or decider.is_municipal_admin):
        raise ForbiddenError("Only municipal/platform administrators can verify repair evidence")
    if event.submitted_by is not None and event.submitted_by == decider.id:
        raise ForbiddenError("The officer who submitted evidence cannot verify it")
    if event.outcome not in {VerificationOutcome.PENDING, VerificationOutcome.INSUFFICIENT_EVIDENCE}:
        raise ConflictError("Verification already decided", code="VERIFICATION_ALREADY_DECIDED")
    if outcome == VerificationOutcome.PENDING:
        raise ValidationError("A terminal verification outcome is required")
    event.outcome = outcome
    event.decided_by = decider.id
    event.decided_at = utcnow()
    event.notes = f"{event.notes or ''}\nHuman decision: {notes}".strip()
    if outcome == VerificationOutcome.VERIFIED_RESOLVED:
        edges = (
            await db.execute(
                select(GraphEdge)
                .join(IssueEdgeLink, IssueEdgeLink.edge_id == GraphEdge.id)
                .where(IssueEdgeLink.issue_id == issue.id)
            )
        ).scalars().all()
        for edge in edges:
            edge.condition = "GOOD"
            edge.verification_status = "VERIFIED"
            edge.last_verified_at = utcnow()
        event.ai_output = {
            **(event.ai_output or {}),
            "human_decision": {
                "outcome": outcome.value,
                "notes": notes,
                "decided_by": str(decider.id),
                "decided_at": event.decided_at.isoformat(),
            },
        }
        await db.flush()
        await transition_issue(
            db,
            issue=issue,
            target=IssueStatus.RESOLVED,
            actor=decider,
            reason=notes,
            evidence_media_id=event.evidence_media_id,
            request_id=request_id,
            ip_hash=ip_hash,
        )
        try:
            from app.routing.impact import compute_accessibility_summary

            if issue.ward_id:
                summary = await compute_accessibility_summary(db, issue.ward_id)
                event_data = dict(event.ai_output or {})
                event_data["post_verification_accessibility"] = {
                    "available": summary.get("available", False),
                    "note": "Accessibility model recalculated after verified repair.",
                }
                event.ai_output = event_data
                await db.commit()
        except Exception:  # noqa: BLE001
            logger.exception("post_verification_accessibility_failed")
    elif outcome == VerificationOutcome.PARTIALLY_RESOLVED:
        await transition_issue(
            db,
            issue=issue,
            target=IssueStatus.IN_PROGRESS,
            actor=decider,
            reason=notes,
            evidence_media_id=event.evidence_media_id,
            request_id=request_id,
            ip_hash=ip_hash,
        )
    elif outcome == VerificationOutcome.NOT_RESOLVED:
        await transition_issue(
            db,
            issue=issue,
            target=IssueStatus.REOPENED,
            actor=decider,
            reason=notes,
            evidence_media_id=event.evidence_media_id,
            request_id=request_id,
            ip_hash=ip_hash,
        )
    # INSUFFICIENT_EVIDENCE leaves the issue in VERIFICATION_PENDING.
    await record_audit(
        db,
        action="VERIFICATION_DECIDED",
        entity_type="verification_event",
        entity_id=event.id,
        actor_user_id=decider.id,
        after={
            "issue_id": str(issue.id),
            "outcome": outcome.value,
            "notes": notes,
        },
        request_id=request_id,
        ip_hash=ip_hash,
    )
    await db.commit()
    await db.refresh(event)
    await db.refresh(issue)
    return event


async def list_issue_verifications(
    db: AsyncSession, issue_id: uuid.UUID
) -> list[VerificationEvent]:
    return list(
        (
            await db.execute(
                select(VerificationEvent)
                .where(VerificationEvent.issue_id == issue_id)
                .order_by(VerificationEvent.created_at.desc())
            )
        ).scalars().all()
    )
