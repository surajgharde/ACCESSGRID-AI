"""Deterministic, explainable infrastructure priority scoring.

Gemini is never asked to invent a numerical priority. Every component is
computed from stored records, normalised, and documented.
"""

from __future__ import annotations

import math
import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.deps import Principal
from app.core.errors import ForbiddenError
from app.models.enums import (
    AssignmentStatus,
    IssueCategory,
    IssueStatus,
    MobilityType,
    PriorityAction,
    PublicMediaStatus,
    Severity,
    VerificationOutcome,
)
from app.models.geospatial import IssueEdgeLink
from app.models.reporting import (
    Issue,
    IssueAssignment,
    IssueConfirmation,
    IssueReportLink,
    ReportMedia,
    VerificationEvent,
)
from app.services.audit import record_audit

SEVERITY_SCORE = {
    Severity.UNKNOWN.value: 0.20,
    Severity.LOW.value: 0.35,
    Severity.MEDIUM.value: 0.55,
    Severity.HIGH.value: 0.80,
    Severity.CRITICAL.value: 1.00,
}
DEFAULT_WEIGHTS = {
    "severity": 28.0,
    "hazard": 12.0,
    "confirmations": 12.0,
    "age": 10.0,
    "accessibility": 20.0,
    "recurrence": 8.0,
    "sla": 5.0,
    "verification": 5.0,
}
FORMULA_VERSION = "priority-v1"


async def _latest_verification(db: AsyncSession, issue_id: uuid.UUID) -> VerificationEvent | None:
    return (
        await db.execute(
            select(VerificationEvent)
            .where(VerificationEvent.issue_id == issue_id)
            .order_by(VerificationEvent.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


async def compute_priority(db: AsyncSession, issue: Issue) -> dict:
    settings = get_settings()
    weights = {**DEFAULT_WEIGHTS, **settings.priority_weight_map}
    now = datetime.now(timezone.utc)
    age_days = max(0, (now - issue.first_reported_at).days)
    confirmation_count = int(
        await db.scalar(
            select(func.count(IssueConfirmation.id)).where(IssueConfirmation.issue_id == issue.id)
        )
        or 0
    )
    hazard = bool((issue.attributes or {}).get("possible_public_hazards"))
    recurrence = int(issue.reopened_count or 0)
    active_assignment = (
        await db.execute(
            select(IssueAssignment).where(
                IssueAssignment.issue_id == issue.id,
                IssueAssignment.status.in_([AssignmentStatus.PENDING, AssignmentStatus.ACCEPTED]),
            )
        )
    ).scalar_one_or_none()
    sla_overdue = bool(
        active_assignment
        and active_assignment.sla_due_at is not None
        and active_assignment.sla_due_at < now
    )
    approved_media_count = int(
        await db.scalar(
            select(func.count(ReportMedia.id))
            .join(IssueReportLink, IssueReportLink.report_id == ReportMedia.report_id)
            .where(
                IssueReportLink.issue_id == issue.id,
                ReportMedia.public_status == PublicMediaStatus.APPROVED,
            )
        )
        or 0
    )
    edge_link_count = int(
        await db.scalar(
            select(func.count(IssueEdgeLink.id)).where(IssueEdgeLink.issue_id == issue.id)
        )
        or 0
    )
    latest_verification = await _latest_verification(db, issue.id)
    verification_confidence = 0.0
    if approved_media_count:
        verification_confidence += 0.45
    if edge_link_count:
        verification_confidence += 0.30
    if latest_verification is not None and latest_verification.outcome != VerificationOutcome.PENDING:
        verification_confidence += 0.15
    if issue.last_verified_at is not None:
        verification_confidence += 0.10
    verification_confidence = min(1.0, verification_confidence)

    impact = None
    try:
        from app.routing.impact import compute_issue_mobility_impact

        impact = await compute_issue_mobility_impact(
            db, issue, profiles=[MobilityType.GENERAL, MobilityType.WHEELCHAIR]
        )
    except Exception:  # noqa: BLE001 - graph data can be incomplete
        impact = None
    accessibility = 0.0
    if impact and impact.get("available"):
        max_unreachable = 0
        max_disconnected = 0
        detour_score = 0.0
        for metrics in impact.get("profiles", {}).values():
            max_unreachable = max(max_unreachable, len(metrics.get("unreachable_destinations", [])))
            max_disconnected = max(max_disconnected, int(metrics.get("newly_disconnected_nodes", 0)))
            detour_score = max(
                detour_score,
                min(1.0, float(metrics.get("maximum_detour_m", 0.0)) / 1000.0),
            )
        accessibility = min(
            1.0,
            0.5 * min(1.0, max_unreachable / 2.0)
            + 0.3 * min(1.0, max_disconnected / 10.0)
            + 0.2 * detour_score,
        )
    else:
        accessibility = min(1.0, edge_link_count / 3.0) * 0.4

    components = {
        "severity": {
            "raw": issue.severity.value,
            "normalized": SEVERITY_SCORE.get(issue.severity.value, 0.2),
            "weight": weights.get("severity", 0.0),
        },
        "hazard": {
            "raw": hazard,
            "normalized": 1.0 if hazard else 0.0,
            "weight": weights.get("hazard", 0.0),
        },
        "confirmations": {
            "raw": confirmation_count,
            "normalized": min(1.0, math.log1p(confirmation_count) / math.log1p(10)),
            "weight": weights.get("confirmations", 0.0),
        },
        "age": {
            "raw_days": age_days,
            "normalized": min(1.0, age_days / 90.0),
            "weight": weights.get("age", 0.0),
        },
        "accessibility": {
            "raw": "modelled graph impact" if impact and impact.get("available") else "edge-link proxy",
            "normalized": accessibility,
            "weight": weights.get("accessibility", 0.0),
        },
        "recurrence": {
            "raw": recurrence,
            "normalized": min(1.0, recurrence / 3.0),
            "weight": weights.get("recurrence", 0.0),
        },
        "sla": {
            "raw": sla_overdue,
            "normalized": 1.0 if sla_overdue else 0.0,
            "weight": weights.get("sla", 0.0),
        },
        "verification": {
            "raw": verification_confidence,
            "normalized": verification_confidence,
            "weight": weights.get("verification", 0.0),
        },
    }
    total_weight = sum(component["weight"] for component in components.values()) or 1.0
    for component in components.values():
        component["contribution"] = round(
            component["normalized"] * component["weight"] / total_weight * 100.0, 2
        )
    score = round(sum(component["contribution"] for component in components.values()), 2)
    missing_evidence: list[str] = []
    if not approved_media_count:
        missing_evidence.append("No approved public media evidence")
    if not edge_link_count:
        missing_evidence.append("Issue is not linked to a verified pedestrian-graph edge")
    if not confirmation_count:
        missing_evidence.append("No independent citizen confirmations")
    if issue.department_id is None:
        missing_evidence.append("No verified responsible department rule matched")
    if issue.severity == Severity.UNKNOWN:
        missing_evidence.append("Severity is unclassified")
    sorted_components = sorted(
        (
            (name, component)
            for name, component in components.items()
            if component["contribution"] > 0
        ),
        key=lambda item: item[1]["contribution"],
        reverse=True,
    )
    main_factors = [
        f"{name}: {component['contribution']} points"
        for name, component in sorted_components[:4]
    ]
    if issue.category == IssueCategory.OTHER or issue.subcategory == "requires_manual_classification":
        action = PriorityAction.MANUAL_CLASSIFICATION
    elif missing_evidence and score < 45:
        action = PriorityAction.GATHER_MORE_EVIDENCE
    elif score >= 75:
        action = PriorityAction.IMMEDIATE_INSPECTION
    elif score >= 50:
        action = PriorityAction.SCHEDULE_INSPECTION
    else:
        action = PriorityAction.ROUTINE_REVIEW
    manual = (issue.priority_breakdown or {}).get("manual_override")
    effective_score = float(manual["score"]) if manual else score
    return {
        "issue_id": str(issue.id),
        "priority_score": round(effective_score, 2),
        "computed_score": score,
        "breakdown": components,
        "main_factors": main_factors,
        "missing_evidence": missing_evidence,
        "recommended_action": action.value,
        "manual_override": manual,
        "formula_version": FORMULA_VERSION,
        "assumptions": [
            "Each metric is normalised to 0-1 and combined with configurable weights.",
            "Confirmations use log scaling; age saturates at 90 days.",
            "Accessibility uses deterministic graph modelling with documented sampling.",
            "Service-level targets are internal configurable targets, not legal deadlines.",
            "Missing evidence reduces confidence but does not silently invent data.",
        ],
        "weights": weights,
    }


async def refresh_priority(
    db: AsyncSession, issue: Issue, *, persist: bool = True
) -> dict:
    result = await compute_priority(db, issue)
    if persist:
        issue.priority_score = result["priority_score"]
        issue.priority_breakdown = {
            **(issue.priority_breakdown or {}),
            "formula_version": result["formula_version"],
            "weights": result["weights"],
            "components": result["breakdown"],
            "main_factors": result["main_factors"],
            "missing_evidence": result["missing_evidence"],
            "recommended_action": result["recommended_action"],
            "computed_at": datetime.now(timezone.utc).isoformat(),
        }
        if result["manual_override"]:
            issue.priority_breakdown["manual_override"] = result["manual_override"]
        await db.commit()
    return result


async def override_priority(
    db: AsyncSession,
    *,
    issue: Issue,
    score: float,
    reason: str,
    admin: Principal,
    request_id: str | None,
) -> dict:
    if not (admin.is_platform_admin or admin.is_municipal_admin):
        raise ForbiddenError("Only municipal/platform administrators can override priority")
    override = {
        "score": score,
        "reason": reason,
        "by_user_id": str(admin.id),
        "at": datetime.now(timezone.utc).isoformat(),
    }
    before_score = float(issue.priority_score) if issue.priority_score is not None else None
    breakdown = dict(issue.priority_breakdown or {})
    breakdown["manual_override"] = override
    issue.priority_score = score
    issue.priority_breakdown = breakdown
    await record_audit(
        db,
        action="PRIORITY_OVERRIDDEN",
        entity_type="issue",
        entity_id=issue.id,
        actor_user_id=admin.id,
        before={"priority_score": before_score},
        after={"manual_override": override},
        request_id=request_id,
    )
    await db.commit()
    return override
