"""Core civic issue lifecycle, authorisation, serialisation and workflows."""

from __future__ import annotations

import logging
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.deps import Principal, ensure_city_scope
from app.core.errors import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.core.lifecycle import assert_transition, allowed_next_statuses
from app.models.enums import (
    AssignmentStatus,
    EdgeIssueMatchStatus,
    IssueStatus,
    LinkType,
    NotificationType,
    ReportStatus,
    RoleCode,
    Severity,
    VerificationOutcome,
    VerificationType,
)
from app.models.government import City, Department, Jurisdiction, Officer, Ward
from app.models.identity import User
from app.models.reporting import (
    AIAnalysisRun,
    Issue,
    IssueAssignment,
    IssueComment,
    IssueConfirmation,
    IssueReportLink,
    IssueStatusHistory,
    Report,
    ReportMedia,
    VerificationEvent,
)
from app.models.geospatial import IssueEdgeLink, GraphEdge
from app.repositories.geo import ensure_issue_edge_links
from app.schemas.common import GeoPoint
from app.schemas.issues import (
    AuthorityIssueDetailOut,
    AuthorityIssueOut,
    IssueDetailPublicOut,
    IssuePublicOut,
    IssueTimelineEntry,
    PublicMediaOut,
)
from app.services.audit import record_audit
from app.services.events import publish_public_event
from app.services.geo import lat_expr, lon_expr
from app.services.outbox import (
    build_payload,
    enqueue_outbox,
    schedule_outbox_dispatch,
)
from app.services.storage import get_storage

logger = logging.getLogger(__name__)

PUBLIC_EXPOSED_STATUSES = {
    IssueStatus.PUBLISHED,
    IssueStatus.ASSIGNED,
    IssueStatus.ACKNOWLEDGED,
    IssueStatus.IN_PROGRESS,
    IssueStatus.RESOLUTION_SUBMITTED,
    IssueStatus.VERIFICATION_PENDING,
    IssueStatus.RESOLVED,
    IssueStatus.REOPENED,
}


def generate_public_reference() -> str:
    year = datetime.now(timezone.utc).year
    return f"AGI-{year}-{secrets.token_hex(4).upper()}"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _freshness(last_verified_at: datetime | None) -> str:
    if last_verified_at is None:
        return "UNKNOWN"
    age_days = (utcnow() - last_verified_at).days
    if age_days <= 30:
        return "FRESH"
    if age_days <= 180:
        return "AGING"
    return "STALE"


async def _issue_coordinates(db: AsyncSession, issue_id: uuid.UUID) -> GeoPoint | None:
    row = (
        await db.execute(
            select(lat_expr(Issue.location), lon_expr(Issue.location)).where(Issue.id == issue_id)
        )
    ).first()
    if row is None or row[0] is None:
        return None
    return GeoPoint(lat=float(row[0]), lon=float(row[1]))


async def _approved_public_media(
    db: AsyncSession, issue_id: uuid.UUID, *, limit: int = 4
) -> list[PublicMediaOut]:
    from app.models.enums import PublicMediaStatus

    rows = (
        await db.execute(
            select(ReportMedia)
            .join(IssueReportLink, IssueReportLink.report_id == ReportMedia.report_id)
            .where(
                IssueReportLink.issue_id == issue_id,
                ReportMedia.public_status == PublicMediaStatus.APPROVED,
            )
            .order_by(ReportMedia.created_at)
            .limit(limit)
        )
    ).scalars().all()
    storage = get_storage()
    result: list[PublicMediaOut] = []
    for media in rows:
        url = None
        if media.public_key:
            try:
                url = await storage.presigned_get_url(media.public_key, public=True)
            except Exception:  # pragma: no cover - storage dependent
                logger.warning("public_media_url_failed", extra={"media_id": str(media.id)})
        result.append(
            PublicMediaOut(
                id=media.id,
                media_type=media.media_type,
                mime_type=media.mime_type,
                url=url,
                approved_at=media.updated_at,
            )
        )
    return result


async def _active_assignment(
    db: AsyncSession, issue_id: uuid.UUID
) -> tuple[IssueAssignment, Officer, User] | None:
    row = (
        await db.execute(
            select(IssueAssignment, Officer, User)
            .join(Officer, Officer.id == IssueAssignment.officer_id)
            .join(User, User.id == Officer.user_id)
            .where(
                IssueAssignment.issue_id == issue_id,
                IssueAssignment.status.in_([AssignmentStatus.PENDING, AssignmentStatus.ACCEPTED]),
            )
            .order_by(IssueAssignment.assigned_at.desc())
            .limit(1)
        )
    ).first()
    return (row[0], row[1], row[2]) if row else None


async def _latest_verification(db: AsyncSession, issue_id: uuid.UUID) -> VerificationEvent | None:
    return (
        await db.execute(
            select(VerificationEvent)
            .where(VerificationEvent.issue_id == issue_id)
            .order_by(VerificationEvent.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


async def _names(
    db: AsyncSession, issue: Issue
) -> tuple[str | None, str | None, str | None, str | None]:
    city_name = await db.scalar(select(City.name).where(City.id == issue.city_id))
    ward_name = await db.scalar(select(Ward.name).where(Ward.id == issue.ward_id)) if issue.ward_id else None
    jurisdiction_name = (
        await db.scalar(select(Jurisdiction.name).where(Jurisdiction.id == issue.jurisdiction_id))
        if issue.jurisdiction_id
        else None
    )
    department_name = (
        await db.scalar(select(Department.name).where(Department.id == issue.department_id))
        if issue.department_id
        else None
    )
    return city_name, ward_name, jurisdiction_name, department_name


async def serialize_public_issue(
    db: AsyncSession, issue: Issue, *, detail: bool = False
) -> IssuePublicOut | IssueDetailPublicOut:
    coords = await _issue_coordinates(db, issue.id)
    if coords is None:
        raise NotFoundError("Issue location is unavailable")
    city_name, ward_name, _, department_name = await _names(db, issue)
    latest = await _latest_verification(db, issue.id)
    media = await _approved_public_media(db, issue.id)
    base = dict(
        id=issue.id,
        public_reference=issue.public_reference,
        title=issue.title,
        description=issue.description,
        category=issue.category.value,
        subcategory=issue.subcategory,
        severity=issue.severity,
        status=issue.status,
        location=coords,
        address_text=issue.address_text,
        city_name=city_name,
        ward_name=ward_name,
        department_name=department_name,
        confirmation_count=issue.confirmation_count,
        report_count=issue.report_count,
        first_reported_at=issue.first_reported_at,
        last_verified_at=issue.last_verified_at,
        resolved_at=issue.resolved_at,
        created_at=issue.created_at,
        updated_at=issue.updated_at,
        is_demo=issue.is_demo,
        public_media=media,
        evidence_freshness=_freshness(issue.last_verified_at),
        last_verification_outcome=latest.outcome if latest else None,
    )
    if not detail:
        return IssuePublicOut(**base)
    history = (
        await db.execute(
            select(IssueStatusHistory)
            .where(IssueStatusHistory.issue_id == issue.id)
            .order_by(IssueStatusHistory.created_at)
        )
    ).scalars().all()
    timeline = [
        IssueTimelineEntry(
            id=entry.id,
            previous_status=entry.previous_status,
            new_status=entry.new_status,
            actor_category="SYSTEM"
            if entry.actor_role is None
            else ("CITIZEN" if entry.actor_role == RoleCode.CITIZEN.value else "MUNICIPAL"),
            reason=None,
            created_at=entry.created_at,
            evidence_media_id=entry.evidence_media_id,
        )
        for entry in history
    ]
    affected = issue.attributes.get("affected_mobility_profiles", [])
    hazards = issue.attributes.get("possible_public_hazards", [])
    linked_count = await db.scalar(
        select(func.count(IssueReportLink.id)).where(IssueReportLink.issue_id == issue.id)
    )
    return IssueDetailPublicOut(
        **base,
        timeline=timeline,
        affected_mobility_profiles=affected,
        possible_hazards=hazards,
        linked_report_count=int(linked_count or 0),
    )


async def serialize_authority_issue(
    db: AsyncSession, issue: Issue, principal: Principal, *, detail: bool = False
) -> AuthorityIssueOut | AuthorityIssueDetailOut:
    coords = await _issue_coordinates(db, issue.id)
    if coords is None:
        raise NotFoundError("Issue location is unavailable")
    city_name, ward_name, jurisdiction_name, department_name = await _names(db, issue)
    assignment = await _active_assignment(db, issue.id)
    latest = await _latest_verification(db, issue.id)
    media = await _approved_public_media(db, issue.id)
    module_base = dict(
        id=issue.id,
        public_reference=issue.public_reference,
        title=issue.title,
        description=issue.description,
        category=issue.category.value,
        subcategory=issue.subcategory,
        severity=issue.severity,
        status=issue.status,
        is_public=issue.is_public,
        location=coords,
        address_text=issue.address_text,
        city_id=issue.city_id,
        city_name=city_name,
        ward_id=issue.ward_id,
        ward_name=ward_name,
        jurisdiction_id=issue.jurisdiction_id,
        jurisdiction_name=jurisdiction_name,
        department_id=issue.department_id,
        department_name=department_name,
        confirmation_count=issue.confirmation_count,
        report_count=issue.report_count,
        reopened_count=issue.reopened_count,
        priority_score=float(issue.priority_score) if issue.priority_score is not None else None,
        priority_breakdown=issue.priority_breakdown or {},
        first_reported_at=issue.first_reported_at,
        last_verified_at=issue.last_verified_at,
        resolved_at=issue.resolved_at,
        created_at=issue.created_at,
        updated_at=issue.updated_at,
        is_demo=issue.is_demo,
        assigned_officer_id=assignment[1].id if assignment else None,
        assigned_officer_name=assignment[2].full_name if assignment else None,
        assignment_id=assignment[0].id if assignment else None,
        assignment_status=assignment[0].status if assignment else None,
        assignment_sla_due_at=assignment[0].sla_due_at if assignment else None,
        allowed_next_statuses=allowed_next_statuses(issue.status, principal.roles),
        latest_verification=(
            {
                "id": str(latest.id),
                "type": latest.verification_type.value,
                "outcome": latest.outcome.value,
                "decided_at": latest.decided_at.isoformat() if latest.decided_at else None,
                "ai_suggested_outcome": (latest.ai_output or {}).get("suggested_outcome"),
            }
            if latest
            else None
        ),
    )
    if not detail:
        return AuthorityIssueOut(**module_base)

    history = (
        await db.execute(
            select(IssueStatusHistory)
            .where(IssueStatusHistory.issue_id == issue.id)
            .order_by(IssueStatusHistory.created_at)
        )
    ).scalars().all()
    timeline = [
        IssueTimelineEntry(
            id=entry.id,
            previous_status=entry.previous_status,
            new_status=entry.new_status,
            actor_category=entry.actor_role or "SYSTEM",
            reason=entry.reason,
            created_at=entry.created_at,
            evidence_media_id=entry.evidence_media_id,
        )
        for entry in history
    ]
    comments = (
        await db.execute(
            select(IssueComment, User)
            .join(User, User.id == IssueComment.author_user_id)
            .where(IssueComment.issue_id == issue.id)
            .order_by(IssueComment.created_at)
        )
    ).all()
    linked_reports = (
        await db.execute(
            select(IssueReportLink, Report, User)
            .join(Report, Report.id == IssueReportLink.report_id)
            .join(User, User.id == Report.citizen_id)
            .where(IssueReportLink.issue_id == issue.id)
            .order_by(IssueReportLink.created_at)
        )
    ).all()
    edge_links = (
        await db.execute(
            select(IssueEdgeLink, GraphEdge)
            .join(GraphEdge, GraphEdge.id == IssueEdgeLink.edge_id)
            .where(IssueEdgeLink.issue_id == issue.id)
        )
    ).all()
    private_media = (
        await db.execute(
            select(ReportMedia)
            .join(IssueReportLink, IssueReportLink.report_id == ReportMedia.report_id)
            .where(IssueReportLink.issue_id == issue.id)
            .order_by(ReportMedia.created_at)
        )
    ).scalars().all()
    return AuthorityIssueDetailOut(
        **module_base,
        timeline=timeline,
        comments=[
            {
                "id": str(comment.id),
                "author_name": user.full_name,
                "author_role": "MUNICIPAL",
                "body": comment.body,
                "visibility": comment.visibility,
                "created_at": comment.created_at.isoformat(),
            }
            for comment, user in comments
        ],
        linked_reports=[
            {
                "id": str(report.id),
                "link_type": link.link_type.value,
                "status": report.status.value,
                "title": report.title,
                "citizen_name": user.full_name,
                "citizen_email": user.email,
                "language": report.language,
                "created_at": report.created_at.isoformat(),
            }
            for link, report, user in linked_reports
        ],
        edge_links=[
            {
                "id": str(link.id),
                "link_id": str(link.id),
                "edge_id": str(link.edge_id),
                "match_status": link.match_status.value,
                "status": link.match_status.value,
                "confidence": float(link.confidence),
                "distance_m": float(link.distance_m) if link.distance_m is not None else None,
                "name": edge.name,
                "condition": edge.condition.value,
            }
            for link, edge in edge_links
        ],
        internal_reporters=[
            {
                "report_id": str(report.id),
                "citizen_name": user.full_name,
                "citizen_email": user.email,
            }
            for _, report, user in linked_reports
        ],
        public_media=media,
        private_media=[
            {
                "id": str(item.id),
                "report_id": str(item.report_id) if item.report_id else None,
                "filename": item.original_filename,
                "media_type": item.media_type.value,
                "mime_type": item.mime_type,
                "size_bytes": item.size_bytes,
                "public_status": item.public_status.value,
                "redaction_status": item.redaction_status.value,
                "created_at": item.created_at.isoformat(),
            }
            for item in private_media
        ],
    )


async def create_issue_from_report(
    db: AsyncSession,
    *,
    report: Report,
    run: AIAnalysisRun,
    citizen: Principal,
    request_id: str | None,
    ip_hash: str | None,
) -> Issue:
    if report.city_id is None:
        raise ValidationError("Report location must resolve to a configured city")
    structured = run.structured_output or {}
    analysis = structured.get("analysis") or {}
    observations = analysis.get("observations") or []
    primary_index = int(analysis.get("primary_observation_index", 0))
    if not observations or primary_index >= len(observations):
        raise ValidationError("AI draft is not available for confirmation", code="DRAFT_MISSING")
    observation = observations[primary_index]
    meta = structured.get("meta") or {}
    routing = meta.get("routing") or {}
    department_id = routing.get("department_id")
    if department_id:
        # Confirm that the rule-selected department still exists and is active.
        active = await db.scalar(
            select(Department.id).where(
                Department.id == uuid.UUID(str(department_id)), Department.is_active.is_(True)
            )
        )
        department_id = active
    title = (observation.get("title") or "Civic infrastructure issue")[:220]
    description = (observation.get("description") or report.description or "")[:8000]
    reference = generate_public_reference()
    for _ in range(5):
        if await db.scalar(select(Issue.id).where(Issue.public_reference == reference)) is None:
            break
        reference = generate_public_reference()
    issue = Issue(
        public_reference=reference,
        title=title,
        description=description,
        category=observation.get("category"),
        subcategory=observation.get("subcategory"),
        severity=observation.get("severity") or Severity.UNKNOWN,
        status=IssueStatus.PENDING_REVIEW,
        is_public=False,
        city_id=report.city_id,
        ward_id=report.ward_id,
        jurisdiction_id=report.jurisdiction_id,
        department_id=uuid.UUID(str(department_id)) if department_id else None,
        location=report.location,
        address_text=report.address_text,
        first_reported_at=report.submitted_at or utcnow(),
        confirmation_count=1,
        report_count=1,
        embedding=report.embedding,
        created_by_ai=True,
        is_demo=report.is_demo,
        attributes={
            "affected_mobility_profiles": observation.get("affected_mobility_profiles", []),
            "possible_public_hazards": observation.get("possible_public_hazards", []),
            "duration": observation.get("duration"),
            "ai_run_id": str(run.id),
            "ai_mode": run.mode,
            "routing": routing,
        },
        priority_breakdown={},
    )
    db.add(issue)
    await db.flush()
    db.add(
        IssueReportLink(
            issue_id=issue.id,
            report_id=report.id,
            link_type=LinkType.PRIMARY,
            linked_by=citizen.id,
            notes="Primary report confirmed by citizen",
        )
    )
    db.add(
        IssueStatusHistory(
            issue_id=issue.id,
            previous_status=None,
            new_status=IssueStatus.PENDING_REVIEW,
            actor_user_id=citizen.id,
            actor_role=RoleCode.CITIZEN.value,
            reason="Citizen confirmed the AI-assisted complaint draft",
            attributes={"analysis_run_id": str(run.id)},
        )
    )
    report.status = ReportStatus.PENDING_REVIEW
    report.citizen_confirmed_at = utcnow()
    if not report.title:
        report.title = title
    await record_audit(
        db,
        action="ISSUE_CREATED_FROM_REPORT",
        entity_type="issue",
        entity_id=issue.id,
        actor_user_id=citizen.id,
        after={
            "public_reference": issue.public_reference,
            "status": issue.status.value,
            "report_id": str(report.id),
            "department_id": str(issue.department_id) if issue.department_id else None,
        },
        request_id=request_id,
        ip_hash=ip_hash,
    )
    return issue


async def _linked_citizen_ids(db: AsyncSession, issue_id: uuid.UUID) -> list[uuid.UUID]:
    rows = (
        await db.execute(
            select(Report.citizen_id)
            .join(IssueReportLink, IssueReportLink.report_id == Report.id)
            .where(IssueReportLink.issue_id == issue_id)
            .distinct()
        )
    ).all()
    return [row[0] for row in rows]


def _issue_public_payload(issue: Issue, coords: GeoPoint | None, event: str) -> dict:
    return {
        "event": event,
        "issue_id": str(issue.id),
        "public_reference": issue.public_reference,
        "title": issue.title,
        "category": issue.category.value,
        "subcategory": issue.subcategory,
        "severity": issue.severity.value,
        "status": issue.status.value,
        "confirmation_count": issue.confirmation_count,
        "location": {"lat": coords.lat, "lon": coords.lon} if coords else None,
        "last_verified_at": issue.last_verified_at.isoformat() if issue.last_verified_at else None,
        "resolved_at": issue.resolved_at.isoformat() if issue.resolved_at else None,
        "updated_at": issue.updated_at.isoformat() if issue.updated_at else utcnow().isoformat(),
    }


async def _emit_issue_event(
    db: AsyncSession,
    *,
    issue: Issue,
    event_type: str,
    notification_type: NotificationType | None,
    title: str,
    body: str,
    link: str,
    extra_recipients: list[uuid.UUID] | None = None,
    idempotency_suffix: str,
    public_event: bool = False,
) -> uuid.UUID | None:
    recipients = await _linked_citizen_ids(db, issue.id)
    recipients.extend(extra_recipients or [])
    recipients = list(dict.fromkeys(recipients))
    public_payload = None
    if public_event:
        coords = await _issue_coordinates(db, issue.id)
        public_payload = {
            "type": event_type,
            "data": _issue_public_payload(issue, coords, event_type),
        }
    event = await enqueue_outbox(
        db,
        event_type=event_type,
        aggregate_type="issue",
        aggregate_id=issue.id,
        idempotency_key=f"issue:{issue.id}:{idempotency_suffix}",
        payload=build_payload(
            notification_type=notification_type,
            title=title,
            body=body,
            link=link,
            recipients=recipients,
            public_event=public_payload,
        ),
    )
    return event.id if event else None


async def transition_issue(
    db: AsyncSession,
    *,
    issue: Issue,
    target: IssueStatus,
    actor: Principal,
    reason: str | None,
    evidence_media_id: uuid.UUID | None = None,
    request_id: str | None = None,
    ip_hash: str | None = None,
) -> Issue:
    ensure_city_scope(actor, issue.city_id)
    if target == IssueStatus.ASSIGNED:
        raise ValidationError(
            "Use the assignment endpoint to assign an officer", code="USE_ASSIGNMENT_ENDPOINT"
        )
    assert_transition(issue.status, target, actor.roles, reason=reason)
    if target == IssueStatus.RESOLVED:
        latest = await _latest_verification(db, issue.id)
        if latest is None or latest.outcome != VerificationOutcome.VERIFIED_RESOLVED:
            raise ValidationError(
                "Resolution requires a completed human verification decision",
                code="HUMAN_VERIFICATION_REQUIRED",
            )
    if actor.is_officer and not actor.is_municipal_admin and not actor.is_platform_admin:
        if target in {
            IssueStatus.ACKNOWLEDGED,
            IssueStatus.IN_PROGRESS,
            IssueStatus.RESOLUTION_SUBMITTED,
        }:
            assignment = await _active_assignment(db, issue.id)
            if assignment is None or assignment[0].officer_id != actor.officer.id:
                raise ForbiddenError("Only the assigned officer can perform this transition")
    if target == IssueStatus.RESOLUTION_SUBMITTED and evidence_media_id is None:
        raise ValidationError(
            "Completion evidence is required before submitting a resolution",
            code="COMPLETION_EVIDENCE_REQUIRED",
        )
    previous = issue.status
    now = utcnow()
    issue.status = target
    if target == IssueStatus.PUBLISHED:
        issue.is_public = True
        # A published report is not a physical verification.
    elif target == IssueStatus.RESOLVED:
        issue.is_public = True
        issue.resolved_at = now
        issue.last_verified_at = now
    elif target == IssueStatus.REOPENED:
        issue.reopened_count += 1
        issue.resolved_at = None
    elif target == IssueStatus.ASSIGNED:
        issue.is_public = True
    db.add(
        IssueStatusHistory(
            issue_id=issue.id,
            previous_status=previous,
            new_status=target,
            actor_user_id=actor.id,
            actor_role=(RoleCode.PLATFORM_ADMIN.value if actor.is_platform_admin else next(iter(actor.roles), None)),
            reason=reason,
            evidence_media_id=evidence_media_id,
        )
    )
    await record_audit(
        db,
        action="ISSUE_STATUS_TRANSITION",
        entity_type="issue",
        entity_id=issue.id,
        actor_user_id=actor.id,
        before={"status": previous.value},
        after={"status": target.value, "reason": reason},
        request_id=request_id,
        ip_hash=ip_hash,
    )

    # Report lifecycle follows moderation outcomes.
    if target in {
        IssueStatus.PUBLISHED,
        IssueStatus.RESOLVED,
        IssueStatus.REOPENED,
        IssueStatus.REJECTED,
        IssueStatus.DUPLICATE,
    }:
        linked_reports = (
            await db.execute(
                select(Report)
                .join(IssueReportLink, IssueReportLink.report_id == Report.id)
                .where(IssueReportLink.issue_id == issue.id)
            )
        ).scalars().all()
        for report in linked_reports:
            if target == IssueStatus.PUBLISHED and report.status == ReportStatus.PENDING_REVIEW:
                report.status = ReportStatus.CONSOLIDATED
            elif target in {IssueStatus.REJECTED, IssueStatus.DUPLICATE} and report.status in {
                ReportStatus.PENDING_REVIEW,
                ReportStatus.CONSOLIDATED,
            }:
                report.status = ReportStatus.REJECTED
    if target in {IssueStatus.REJECTED, IssueStatus.DUPLICATE}:
        issue.is_public = False

    notification_map = {
        IssueStatus.PUBLISHED: (
            NotificationType.REPORT_APPROVED,
            "Issue published on the civic map",
            f"{issue.public_reference} was approved and is now publicly visible.",
        ),
        IssueStatus.REJECTED: (
            NotificationType.REPORT_REJECTED,
            "Report was not published",
            f"Your report linked to {issue.public_reference} was rejected during moderation.",
        ),
        IssueStatus.IN_PROGRESS: (
            NotificationType.ISSUE_STATUS_UPDATED,
            "Repair work started",
            f"Issue {issue.public_reference} is now in progress.",
        ),
        IssueStatus.RESOLUTION_SUBMITTED: (
            NotificationType.COMPLETION_EVIDENCE_SUBMITTED,
            "Repair evidence submitted",
            f"Completion evidence for {issue.public_reference} is awaiting verification.",
        ),
        IssueStatus.RESOLVED: (
            NotificationType.REPAIR_VERIFIED,
            "Repair verified",
            f"Issue {issue.public_reference} has been verified as resolved.",
        ),
        IssueStatus.REOPENED: (
            NotificationType.ISSUE_REOPENED,
            "Issue reopened",
            f"Issue {issue.public_reference} was reopened.",
        ),
    }
    notification = notification_map.get(target) or (
        NotificationType.ISSUE_STATUS_UPDATED,
        "Issue status updated",
        f"Issue {issue.public_reference} moved to {target.value.replace('_', ' ').lower()}.",
    )
    if target in {IssueStatus.PUBLISHED, IssueStatus.REOPENED}:
        from app.repositories.geo import ensure_issue_edge_links

        try:
            await ensure_issue_edge_links(db, issue, actor_id=actor.id)
        except Exception:  # noqa: BLE001 - graph matching must not block publication
            logger.exception("issue_edge_matching_failed", extra={"issue_id": str(issue.id)})
    public_event = target in {
        IssueStatus.PUBLISHED,
        IssueStatus.RESOLVED,
        IssueStatus.REOPENED,
        IssueStatus.IN_PROGRESS,
        IssueStatus.VERIFICATION_PENDING,
    }
    event_id = await _emit_issue_event(
        db,
        issue=issue,
        event_type=f"issue.{target.value.lower()}",
        notification_type=notification[0],
        title=notification[1],
        body=notification[2],
        link=f"/issues/{issue.id}",
        idempotency_suffix=f"transition:{previous.value}:{target.value}:{now.timestamp()}",
        public_event=public_event,
    )
    await db.commit()
    if event_id:
        await schedule_outbox_dispatch([event_id])
    await db.refresh(issue)
    return issue


async def assign_issue(
    db: AsyncSession,
    *,
    issue: Issue,
    officer_id: uuid.UUID,
    admin: Principal,
    reason: str | None,
    sla_days: int | None,
    request_id: str | None,
    ip_hash: str | None,
) -> IssueAssignment:
    ensure_city_scope(admin, issue.city_id)
    if not (admin.is_platform_admin or admin.is_municipal_admin):
        raise ForbiddenError("Only municipal administrators can assign issues")
    if issue.status not in {IssueStatus.PUBLISHED, IssueStatus.REOPENED, IssueStatus.ASSIGNED}:
        raise ValidationError(
            "Only published, reopened or already-assigned issues can be assigned",
            code="ISSUE_NOT_ASSIGNABLE",
        )
    officer = await db.get(Officer, officer_id)
    if officer is None or not officer.is_active:
        raise NotFoundError("Officer not found or inactive")
    officer_user = await db.get(User, officer.user_id)
    department_city = await db.scalar(
        select(Department.city_id).where(Department.id == officer.department_id)
    )
    if department_city != issue.city_id:
        raise ValidationError("Officer belongs to a department outside this city")
    if issue.department_id is not None and officer.department_id != issue.department_id:
        raise ValidationError(
            "Officer does not belong to the responsible department for this issue",
            code="OFFICER_DEPARTMENT_MISMATCH",
        )
    if officer.jurisdiction_id and issue.jurisdiction_id and officer.jurisdiction_id != issue.jurisdiction_id:
        raise ValidationError("Officer is outside the issue jurisdiction", code="OFFICER_JURISDICTION_MISMATCH")
    now = utcnow()
    existing = await _active_assignment(db, issue.id)
    if existing is not None:
        existing[0].status = AssignmentStatus.CANCELLED
        existing[0].reason = "Reassigned"
    assignment = IssueAssignment(
        issue_id=issue.id,
        officer_id=officer.id,
        assigned_by=admin.id,
        status=AssignmentStatus.PENDING,
        reason=reason,
        assigned_at=now,
        sla_due_at=now + timedelta(days=sla_days or get_settings().default_sla_days),
    )
    db.add(assignment)
    previous = issue.status
    issue.status = IssueStatus.ASSIGNED
    issue.is_public = True
    if previous != IssueStatus.ASSIGNED:
        db.add(
            IssueStatusHistory(
                issue_id=issue.id,
                previous_status=previous,
                new_status=IssueStatus.ASSIGNED,
                actor_user_id=admin.id,
                actor_role=RoleCode.MUNICIPAL_ADMIN.value if admin.is_municipal_admin else RoleCode.PLATFORM_ADMIN.value,
                reason=reason or f"Assigned to {officer_user.full_name if officer_user else 'officer'}",
            )
        )
    await record_audit(
        db,
        action="ISSUE_ASSIGNED",
        entity_type="issue",
        entity_id=issue.id,
        actor_user_id=admin.id,
        after={
            "officer_id": str(officer.id),
            "assignment_id": str(assignment.id),
            "sla_due_at": assignment.sla_due_at.isoformat() if assignment.sla_due_at else None,
        },
        request_id=request_id,
        ip_hash=ip_hash,
    )
    event = await enqueue_outbox(
        db,
        event_type="issue.assigned",
        aggregate_type="issue",
        aggregate_id=issue.id,
        idempotency_key=f"issue:{issue.id}:assigned:{assignment.id}",
        payload=build_payload(
            notification_type=NotificationType.ISSUE_ASSIGNED,
            title="New issue assigned to you",
            body=f"{issue.public_reference}: {issue.title}",
            link=f"/authority/issues/{issue.id}",
            recipients=[officer.user_id],
        ),
    )
    await db.commit()
    if event:
        await schedule_outbox_dispatch([event.id])
    await db.refresh(assignment)
    return assignment


async def respond_to_assignment(
    db: AsyncSession,
    *,
    assignment: IssueAssignment,
    officer_principal: Principal,
    accept: bool,
    reason: str | None,
    request_id: str | None,
    ip_hash: str | None,
) -> IssueAssignment:
    if officer_principal.officer is None or assignment.officer_id != officer_principal.officer.id:
        raise ForbiddenError("This assignment does not belong to you")
    if assignment.status != AssignmentStatus.PENDING:
        raise ConflictError("Assignment has already been answered", code="ASSIGNMENT_ALREADY_ANSWERED")
    issue = await db.get(Issue, assignment.issue_id)
    if issue is None:
        raise NotFoundError("Issue not found")
    assignment.responded_at = utcnow()
    assignment.reason = reason
    if accept:
        assignment.status = AssignmentStatus.ACCEPTED
        await db.flush()
        await transition_issue(
            db,
            issue=issue,
            target=IssueStatus.ACKNOWLEDGED,
            actor=officer_principal,
            reason=reason or "Assignment accepted",
            request_id=request_id,
            ip_hash=ip_hash,
        )
    else:
        assignment.status = AssignmentStatus.REJECTED
        await db.flush()
        await transition_issue(
            db,
            issue=issue,
            target=IssueStatus.PUBLISHED,
            actor=officer_principal,
            reason=reason or "Assignment rejected by officer",
            request_id=request_id,
            ip_hash=ip_hash,
        )
    await db.refresh(assignment)
    return assignment


async def confirm_issue(
    db: AsyncSession,
    *,
    issue: Issue,
    citizen: Principal,
    comment: str | None,
    media_id: uuid.UUID | None,
    request_id: str | None,
) -> tuple[int, bool]:
    if not citizen.has_role(RoleCode.CITIZEN):
        raise ForbiddenError("Only citizens can confirm civic issues")
    if issue.status not in {
        IssueStatus.PUBLISHED,
        IssueStatus.ASSIGNED,
        IssueStatus.ACKNOWLEDGED,
        IssueStatus.IN_PROGRESS,
        IssueStatus.VERIFICATION_PENDING,
        IssueStatus.REOPENED,
    }:
        raise ValidationError("This issue cannot be confirmed in its current status", code="ISSUE_NOT_CONFIRMABLE")
    existing = await db.scalar(
        select(IssueConfirmation).where(
            IssueConfirmation.issue_id == issue.id, IssueConfirmation.user_id == citizen.id
        )
    )
    if existing is not None:
        return issue.confirmation_count, True
    confirmation = IssueConfirmation(
        issue_id=issue.id,
        user_id=citizen.id,
        comment=comment,
        media_id=media_id,
    )
    db.add(confirmation)
    issue.confirmation_count += 1
    event = await _emit_issue_event(
        db,
        issue=issue,
        event_type="issue.confirmed",
        notification_type=None,
        title="",
        body="",
        link="",
        idempotency_suffix=f"confirmation:{citizen.id}",
        public_event=True,
    )
    await record_audit(
        db,
        action="ISSUE_CONFIRMED",
        entity_type="issue",
        entity_id=issue.id,
        actor_user_id=citizen.id,
        after={"confirmation_count": issue.confirmation_count},
        request_id=request_id,
    )
    await db.commit()
    if event:
        await schedule_outbox_dispatch([event])
    await db.refresh(issue)
    return issue.confirmation_count, False


async def add_issue_comment(
    db: AsyncSession,
    *,
    issue: Issue,
    author: Principal,
    body: str,
    visibility: str,
    request_id: str | None,
) -> IssueComment:
    ensure_city_scope(author, issue.city_id)
    comment = IssueComment(
        issue_id=issue.id,
        author_user_id=author.id,
        body=body,
        visibility=visibility,
    )
    db.add(comment)
    await record_audit(
        db,
        action="ISSUE_COMMENT_ADDED",
        entity_type="issue_comment",
        entity_id=comment.id,
        actor_user_id=author.id,
        after={"issue_id": str(issue.id), "visibility": visibility},
        request_id=request_id,
    )
    await db.commit()
    await db.refresh(comment)
    return comment


async def request_information(
    db: AsyncSession,
    *,
    issue: Issue,
    author: Principal,
    message: str,
    request_id: str | None,
) -> IssueComment:
    """Ask reporters for information and notify them without changing status."""
    ensure_city_scope(author, issue.city_id)
    comment = IssueComment(
        issue_id=issue.id,
        author_user_id=author.id,
        body=message,
        visibility="INTERNAL",
    )
    db.add(comment)
    recipients = await _linked_citizen_ids(db, issue.id)
    event = await enqueue_outbox(
        db,
        event_type="issue.information_requested",
        aggregate_type="issue",
        aggregate_id=issue.id,
        idempotency_key=f"issue:{issue.id}:info-request:{comment.id}",
        payload=build_payload(
            notification_type=NotificationType.ISSUE_STATUS_UPDATED,
            title="More information requested",
            body=f"Municipal staff requested more information about {issue.public_reference}.",
            link=f"/issues/{issue.id}",
            recipients=recipients,
        ),
    )
    await record_audit(
        db,
        action="INFORMATION_REQUESTED",
        entity_type="issue",
        entity_id=issue.id,
        actor_user_id=author.id,
        after={"message": message, "comment_id": str(comment.id)},
        request_id=request_id,
    )
    await db.commit()
    if event:
        await schedule_outbox_dispatch([event.id])
    await db.refresh(comment)
    return comment


def authority_scope_conditions(principal: Principal) -> list:
    if principal.is_platform_admin:
        return []
    conditions = []
    if principal.city_id is None:
        raise ForbiddenError("Municipal account has no configured city scope")
    conditions.append(Issue.city_id == principal.city_id)
    if principal.is_officer and not principal.is_municipal_admin:
        conditions.append(
            or_(Issue.department_id == principal.department_id, Issue.department_id.is_(None))
        )
    return conditions


async def get_issue_for_authority(
    db: AsyncSession, issue_id: uuid.UUID, principal: Principal
) -> Issue:
    issue = await db.get(Issue, issue_id)
    if issue is None:
        raise NotFoundError("Issue not found")
    conditions = authority_scope_conditions(principal)
    if conditions:
        allowed = await db.scalar(
            select(Issue.id).where(Issue.id == issue_id, *conditions)
        )
        if allowed is None:
            raise NotFoundError("Issue not found")
    return issue


def _public_conditions(
    *,
    category: str | None = None,
    subcategory: str | None = None,
    severity: str | None = None,
    status: str | None = None,
    city_id: uuid.UUID | None = None,
    ward_id: uuid.UUID | None = None,
    department_id: uuid.UUID | None = None,
    search: str | None = None,
    bbox=None,
) -> list:
    from app.models.enums import IssueCategory, Severity

    conditions: list = [
        Issue.is_public.is_(True),
        Issue.status.in_(PUBLIC_EXPOSED_STATUSES),
    ]
    if category:
        conditions.append(Issue.category == IssueCategory(category))
    if subcategory:
        conditions.append(Issue.subcategory == subcategory)
    if severity:
        conditions.append(Issue.severity == Severity(severity))
    if status:
        conditions.append(Issue.status == IssueStatus(status))
    if city_id:
        conditions.append(Issue.city_id == city_id)
    if ward_id:
        conditions.append(Issue.ward_id == ward_id)
    if department_id:
        conditions.append(Issue.department_id == department_id)
    if search:
        pattern = f"%{search.strip()}%"
        conditions.append(
            or_(Issue.title.ilike(pattern), Issue.description.ilike(pattern), Issue.public_reference.ilike(pattern))
        )
    if bbox is not None:
        from app.services.geo import bbox_polygon

        conditions.append(
            func.ST_Intersects(Issue.location, func.ST_GeogFromText(bbox_polygon(bbox)))
        )
    return conditions


async def list_public_issues(
    db: AsyncSession,
    *,
    page: int,
    page_size: int,
    category: str | None = None,
    subcategory: str | None = None,
    severity: str | None = None,
    status: str | None = None,
    city_id: uuid.UUID | None = None,
    ward_id: uuid.UUID | None = None,
    department_id: uuid.UUID | None = None,
    search: str | None = None,
    bbox=None,
    sort: str = "-first_reported_at",
) -> tuple[list[IssuePublicOut], int]:
    conditions = _public_conditions(
        category=category,
        subcategory=subcategory,
        severity=severity,
        status=status,
        city_id=city_id,
        ward_id=ward_id,
        department_id=department_id,
        search=search,
        bbox=bbox,
    )
    total = await db.scalar(select(func.count(Issue.id)).where(*conditions))
    sort_map = {
        "-first_reported_at": Issue.first_reported_at.desc(),
        "first_reported_at": Issue.first_reported_at.asc(),
        "-confirmation_count": Issue.confirmation_count.desc(),
        "-updated_at": Issue.updated_at.desc(),
        "-resolved_at": Issue.resolved_at.desc().nullslast(),
    }
    order = sort_map.get(sort, Issue.first_reported_at.desc())
    rows = (
        await db.execute(
            select(Issue)
            .where(*conditions)
            .order_by(order)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    items = [await serialize_public_issue(db, issue) for issue in rows]
    return items, int(total or 0)


async def get_public_issue(db: AsyncSession, issue_id: uuid.UUID) -> Issue:
    issue = await db.get(Issue, issue_id)
    if (
        issue is None
        or not issue.is_public
        or issue.status not in PUBLIC_EXPOSED_STATUSES
    ):
        raise NotFoundError("Issue not found")
    return issue


async def list_authority_issues(
    db: AsyncSession,
    principal: Principal,
    *,
    page: int,
    page_size: int,
    status: str | None = None,
    category: str | None = None,
    severity: str | None = None,
    department_id: uuid.UUID | None = None,
    ward_id: uuid.UUID | None = None,
    jurisdiction_id: uuid.UUID | None = None,
    assigned_to_me: bool = False,
    sla_overdue: bool = False,
    search: str | None = None,
) -> tuple[list[AuthorityIssueOut], int]:
    from app.models.enums import IssueCategory, Severity

    conditions = authority_scope_conditions(principal)
    if status:
        conditions.append(Issue.status == IssueStatus(status))
    if category:
        conditions.append(Issue.category == IssueCategory(category))
    if severity:
        conditions.append(Issue.severity == Severity(severity))
    if department_id:
        conditions.append(Issue.department_id == department_id)
    if ward_id:
        conditions.append(Issue.ward_id == ward_id)
    if jurisdiction_id:
        conditions.append(Issue.jurisdiction_id == jurisdiction_id)
    if search:
        pattern = f"%{search.strip()}%"
        conditions.append(
            or_(
                Issue.title.ilike(pattern),
                Issue.description.ilike(pattern),
                Issue.public_reference.ilike(pattern),
                Issue.address_text.ilike(pattern),
            )
        )
    join_clause = None
    if assigned_to_me or sla_overdue:
        if principal.officer is None and assigned_to_me:
            return [], 0
        join_clause = IssueAssignment
        conditions.append(
            IssueAssignment.status.in_([AssignmentStatus.PENDING, AssignmentStatus.ACCEPTED])
        )
        if assigned_to_me:
            conditions.append(IssueAssignment.officer_id == principal.officer.id)
        if sla_overdue:
            conditions.append(IssueAssignment.sla_due_at.is_not(None))
            conditions.append(IssueAssignment.sla_due_at < utcnow())
    base = select(Issue).where(*conditions)
    count_base = select(func.count(func.distinct(Issue.id))).where(*conditions)
    if join_clause is not None:
        base = base.join(IssueAssignment, IssueAssignment.issue_id == Issue.id)
        count_base = count_base.join(IssueAssignment, IssueAssignment.issue_id == Issue.id)
    elif join_clause is None:
        pass
    total = await db.scalar(count_base)
    rows = (
        await db.execute(
            base.order_by(
                Issue.priority_score.desc().nullslast(),
                Issue.first_reported_at.desc(),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    items = [await serialize_authority_issue(db, issue, principal) for issue in rows]
    return items, int(total or 0)




async def link_report_to_issue(
    db: AsyncSession,
    *,
    issue: Issue,
    report_id: uuid.UUID,
    link_type: str,
    admin: Principal,
    notes: str | None,
    request_id: str | None,
) -> IssueReportLink:
    ensure_city_scope(admin, issue.city_id)
    if not (admin.is_platform_admin or admin.is_municipal_admin):
        raise ForbiddenError("Only administrators can merge reports")
    report = await db.get(Report, report_id)
    if report is None:
        raise NotFoundError("Report not found")
    if report.city_id and report.city_id != issue.city_id:
        raise ValidationError("Report belongs to a different city", code="CROSS_CITY_MERGE")
    existing = await db.scalar(
        select(IssueReportLink).where(
            IssueReportLink.report_id == report_id, IssueReportLink.issue_id != issue.id
        )
    )
    if existing is not None:
        raise ConflictError(
            "Report is already linked to another issue; unlink it there first",
            code="REPORT_ALREADY_LINKED",
        )
    from app.models.enums import LinkType

    link = IssueReportLink(
        issue_id=issue.id,
        report_id=report_id,
        link_type=LinkType(link_type),
        linked_by=admin.id,
        notes=notes,
    )
    db.add(link)
    if issue.report_count == 0:
        issue.report_count = 1
    else:
        issue.report_count += 1
    if link_type in {"DUPLICATE", "EVIDENCE"}:
        issue.confirmation_count += 1
    await record_audit(
        db,
        action="REPORT_LINKED_TO_ISSUE",
        entity_type="issue",
        entity_id=issue.id,
        actor_user_id=admin.id,
        after={"report_id": str(report_id), "link_type": link_type},
        request_id=request_id,
    )
    event = await _emit_issue_event(
        db,
        issue=issue,
        event_type="issue.evidence_linked",
        notification_type=NotificationType.DUPLICATE_LINKED,
        title="Report linked to an existing issue",
        body=f"Your report was linked to {issue.public_reference} as additional evidence.",
        link=f"/issues/{issue.id}",
        extra_recipients=[report.citizen_id],
        idempotency_suffix=f"link:{report_id}",
        public_event=True,
    )
    await db.commit()
    if event:
        await schedule_outbox_dispatch([event])
    await db.refresh(link)
    return link


async def unlink_report_from_issue(
    db: AsyncSession,
    *,
    issue: Issue,
    report_id: uuid.UUID,
    admin: Principal,
    reason: str,
    request_id: str | None,
) -> None:
    ensure_city_scope(admin, issue.city_id)
    if not (admin.is_platform_admin or admin.is_municipal_admin):
        raise ForbiddenError("Only administrators can unmerge reports")
    link = await db.scalar(
        select(IssueReportLink).where(
            IssueReportLink.issue_id == issue.id, IssueReportLink.report_id == report_id
        )
    )
    if link is None:
        raise NotFoundError("Report is not linked to this issue")
    from app.models.enums import LinkType

    if link.link_type == LinkType.PRIMARY:
        raise ValidationError(
            "The primary report cannot be unlinked; reassign or close the issue instead",
            code="PRIMARY_REPORT_LOCKED",
        )
    await db.delete(link)
    issue.report_count = max(1, issue.report_count - 1)
    await record_audit(
        db,
        action="REPORT_UNLINKED_FROM_ISSUE",
        entity_type="issue",
        entity_id=issue.id,
        actor_user_id=admin.id,
        before={"report_id": str(report_id), "link_type": link.link_type.value},
        notes=reason,
        request_id=request_id,
    )
    await db.commit()


async def decide_issue_edge_link(
    db: AsyncSession,
    *,
    issue: Issue,
    link_id: uuid.UUID,
    admin: Principal,
    confirm: bool,
    notes: str | None,
    request_id: str | None,
) -> IssueEdgeLink:
    """Explicitly confirm or reject a spatially ambiguous issue-edge match.

    Routing only uses CONFIRMED links, so an ambiguous match can never silently
    block or unblock a pedestrian route.
    """
    ensure_city_scope(admin, issue.city_id)
    if not (admin.is_platform_admin or admin.is_municipal_admin):
        raise ForbiddenError("Only administrators can confirm edge matches")
    link = await db.get(IssueEdgeLink, link_id)
    if link is None or link.issue_id != issue.id:
        raise NotFoundError("Edge link not found for this issue")
    previous = link.match_status
    link.match_status = (
        EdgeIssueMatchStatus.CONFIRMED if confirm else EdgeIssueMatchStatus.REJECTED
    )
    link.linked_by = admin.id
    link.notes = notes or link.notes
    await record_audit(
        db,
        action="ISSUE_EDGE_LINK_DECIDED",
        entity_type="issue_edge_link",
        entity_id=link.id,
        actor_user_id=admin.id,
        before={"match_status": previous.value},
        after={
            "match_status": link.match_status.value,
            "issue_id": str(issue.id),
            "edge_id": str(link.edge_id),
        },
        request_id=request_id,
    )
    await db.commit()
    await db.refresh(link)
    return link


async def update_issue_attributes(
    db: AsyncSession,
    *,
    issue: Issue,
    admin: Principal,
    severity: Severity | None,
    location: GeoPoint | None,
    address_text: str | None,
    title: str | None,
    description: str | None,
    reason: str,
    request_id: str | None,
    ip_hash: str | None,
) -> Issue:
    """Admin correction of severity/location/metadata with public event emission."""
    ensure_city_scope(admin, issue.city_id)
    if not (admin.is_platform_admin or admin.is_municipal_admin):
        raise ForbiddenError("Only administrators can correct issue attributes")
    from app.services.geo import resolve_location

    before = {
        "severity": issue.severity.value,
        "location": None,
        "title": issue.title,
        "description": issue.description[:200],
        "address_text": issue.address_text,
    }
    coords_before = await _issue_coordinates(db, issue.id)
    if coords_before is not None:
        before["location"] = {"lat": coords_before.lat, "lon": coords_before.lon}
    location_changed = False
    if severity is not None and severity != issue.severity:
        issue.severity = severity
    if title is not None:
        issue.title = title
    if description is not None:
        issue.description = description
    if address_text is not None:
        issue.address_text = address_text
    if location is not None:
        resolved = await resolve_location(db, location)
        if resolved is None or resolved.city_id != issue.city_id:
            raise ValidationError(
                "Corrected location must remain inside the issue's city",
                code="LOCATION_UNVERIFIED",
            )
        old_coords = await _issue_coordinates(db, issue.id)
        if old_coords is None or (
            abs(old_coords.lat - location.lat) > 1e-7
            or abs(old_coords.lon - location.lon) > 1e-7
        ):
            location_changed = True
        issue.location = location.to_ewkt()
        issue.ward_id = resolved.ward_id
        issue.jurisdiction_id = resolved.jurisdiction_id
        if location_changed:
            # Old spatial matches are invalidated; matching is re-run explicitly.
            from sqlalchemy import delete as sa_delete

            await db.execute(
                sa_delete(IssueEdgeLink).where(IssueEdgeLink.issue_id == issue.id)
            )
            await ensure_issue_edge_links(db, issue, actor_id=admin.id)
            issue.priority_score = None
            issue.priority_breakdown = {
                **(issue.priority_breakdown or {}),
                "invalidated_by_location_correction": True,
            }
    await record_audit(
        db,
        action="ISSUE_ATTRIBUTES_CORRECTED",
        entity_type="issue",
        entity_id=issue.id,
        actor_user_id=admin.id,
        before=before,
        after={
            "severity": issue.severity.value,
            "title": issue.title,
            "description": issue.description[:200],
            "address_text": issue.address_text,
            "location_changed": location_changed,
        },
        notes=reason,
        request_id=request_id,
        ip_hash=ip_hash,
    )
    event_type = "issue.location_changed" if location_changed else "issue.severity_changed"
    event = await _emit_issue_event(
        db,
        issue=issue,
        event_type=event_type,
        notification_type=NotificationType.ISSUE_STATUS_UPDATED,
        title="Issue details corrected",
        body=f"Municipal staff corrected details for {issue.public_reference}.",
        link=f"/issues/{issue.id}",
        idempotency_suffix=f"attributes:{event_type}:{utcnow().timestamp()}",
        public_event=True,
    )
    await db.commit()
    if event:
        await schedule_outbox_dispatch([event])
    await db.refresh(issue)
    return issue
