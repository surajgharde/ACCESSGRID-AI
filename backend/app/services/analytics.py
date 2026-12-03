"""Municipal analytics with explicit actual/simulated data separation."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Principal
from app.models.enums import (
    AssignmentStatus,
    IssueStatus,
    Severity,
    VerificationOutcome,
    VerificationType,
)
from app.models.geospatial import IssueEdgeLink
from app.models.government import Department, Ward
from app.models.repair import RepairPlan, SimulationResult
from app.models.reporting import (
    Issue,
    IssueAssignment,
    IssueStatusHistory,
    VerificationEvent,
)
from app.services.geo import lat_expr, lon_expr

ACTIVE_STATUSES = [
    IssueStatus.PUBLISHED,
    IssueStatus.ASSIGNED,
    IssueStatus.ACKNOWLEDGED,
    IssueStatus.IN_PROGRESS,
    IssueStatus.RESOLUTION_SUBMITTED,
    IssueStatus.VERIFICATION_PENDING,
    IssueStatus.REOPENED,
]
SEVERITY_VALUE = {
    "UNKNOWN": 0,
    "LOW": 1,
    "MEDIUM": 2,
    "HIGH": 3,
    "CRITICAL": 4,
}
SEVERITY_WEIGHT = case(
    (Issue.severity == Severity.CRITICAL, 4),
    (Issue.severity == Severity.HIGH, 3),
    (Issue.severity == Severity.MEDIUM, 2),
    (Issue.severity == Severity.LOW, 1),
    else_=0,
)


def _scope(principal: Principal) -> list:
    conditions = []
    if not principal.is_platform_admin:
        if principal.city_id is None:
            from app.core.errors import ForbiddenError

            raise ForbiddenError("Municipal analytics requires a configured city scope")
        conditions.append(Issue.city_id == principal.city_id)
    return conditions


def _meta(include_demo: bool, demo_count: int, total_count: int) -> dict:
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "include_demo": include_demo,
        "demo_issue_count_in_scope": demo_count,
        "total_issue_count_in_scope": total_count,
        "data_scope": "INCLUDES_SYNTHETIC_DEMO" if include_demo else "REAL_RECORDS_ONLY",
        "disclaimer": (
            "Recorded operational metrics are separated from simulated repair/accessibility results. "
            "Modelled journeys are not population counts."
        ),
    }


async def summary(
    db: AsyncSession, principal: Principal, *, include_demo: bool = False
) -> dict:
    scope = _scope(principal)
    base_conditions = [*scope]
    if not include_demo:
        base_conditions.append(Issue.is_demo.is_(False))
    total = int(await db.scalar(select(func.count(Issue.id)).where(*base_conditions)) or 0)
    demo_count = int(
        await db.scalar(select(func.count(Issue.id)).where(*scope, Issue.is_demo.is_(True))) or 0
    )
    active_conditions = [*base_conditions, Issue.status.in_(ACTIVE_STATUSES)]
    active_total = int(await db.scalar(select(func.count(Issue.id)).where(*active_conditions)) or 0)
    by_category = {
        row[0]: int(row[1])
        for row in (
            await db.execute(
                select(Issue.category, func.count(Issue.id))
                .where(*active_conditions)
                .group_by(Issue.category)
            )
        ).all()
    }
    by_status = {
        row[0]: int(row[1])
        for row in (
            await db.execute(
                select(Issue.status, func.count(Issue.id))
                .where(*base_conditions)
                .group_by(Issue.status)
            )
        ).all()
    }
    by_severity = {
        row[0]: int(row[1])
        for row in (
            await db.execute(
                select(Issue.severity, func.count(Issue.id))
                .where(*active_conditions)
                .group_by(Issue.severity)
            )
        ).all()
    }
    resolved_count = int(
        await db.scalar(
            select(func.count(Issue.id)).where(
                *base_conditions, Issue.status == IssueStatus.RESOLVED
            )
        )
        or 0
    )
    reopened_count = int(
        await db.scalar(
            select(func.count(Issue.id)).where(*base_conditions, Issue.reopened_count > 0)
        )
        or 0
    )
    avg_resolution_seconds = await db.scalar(
        select(
            func.avg(
                func.extract("epoch", Issue.resolved_at - Issue.first_reported_at)
            )
        ).where(*base_conditions, Issue.resolved_at.is_not(None))
    )
    latest_verification = (
        select(
            VerificationEvent.issue_id,
            func.max(VerificationEvent.created_at).label("latest"),
        )
        .group_by(VerificationEvent.issue_id)
        .subquery()
    )
    verified_resolved = int(
        await db.scalar(
            select(func.count(func.distinct(VerificationEvent.issue_id)))
            .join(
                latest_verification,
                (VerificationEvent.issue_id == latest_verification.c.issue_id)
                & (VerificationEvent.created_at == latest_verification.c.latest),
            )
            .join(Issue, Issue.id == VerificationEvent.issue_id)
            .where(
                *base_conditions,
                VerificationEvent.outcome == VerificationOutcome.VERIFIED_RESOLVED,
            )
        )
        or 0
    )
    overdue = int(
        await db.scalar(
            select(func.count(IssueAssignment.id))
            .join(Issue, Issue.id == IssueAssignment.issue_id)
            .where(
                *base_conditions,
                IssueAssignment.status.in_([AssignmentStatus.PENDING, AssignmentStatus.ACCEPTED]),
                IssueAssignment.sla_due_at.is_not(None),
                IssueAssignment.sla_due_at < datetime.now(timezone.utc),
            )
        )
        or 0
    )
    return {
        "meta": _meta(include_demo, demo_count, total),
        "totals": {
            "issues": total,
            "active_issues": active_total,
            "resolved_issues": resolved_count,
            "reopened_issue_count": reopened_count,
            "overdue_assignments": overdue,
        },
        "active_by_category": by_category,
        "by_status": by_status,
        "active_by_severity": by_severity,
        "rates": {
            "reopened_issue_rate": round(reopened_count / total, 4) if total else 0.0,
            "verified_resolution_rate": round(verified_resolved / resolved_count, 4)
            if resolved_count
            else 0.0,
            "average_resolution_hours": round(float(avg_resolution_seconds) / 3600.0, 2)
            if avg_resolution_seconds is not None
            else None,
        },
        "definitions": {
            "reopened_issue_rate": "Issues ever reopened / all scoped issues.",
            "verified_resolution_rate": "Latest verification event VERIFIED_RESOLVED / resolved issues.",
            "average_resolution_hours": "Resolved timestamp minus first reported timestamp.",
        },
    }


async def categories(
    db: AsyncSession, principal: Principal, *, include_demo: bool = False
) -> dict:
    scope = _scope(principal)
    conditions = [*scope, Issue.status.in_(ACTIVE_STATUSES)]
    if not include_demo:
        conditions.append(Issue.is_demo.is_(False))
    rows = (
        await db.execute(
            select(
                Issue.category,
                Issue.subcategory,
                func.count(Issue.id),
                func.sum(SEVERITY_WEIGHT),
            )
            .where(*conditions)
            .group_by(Issue.category, Issue.subcategory)
            .order_by(func.count(Issue.id).desc())
        )
    ).all()
    demo = int(
        await db.scalar(select(func.count(Issue.id)).where(*scope, Issue.is_demo.is_(True))) or 0
    )
    return {
        "meta": _meta(include_demo, demo, sum(int(row[2]) for row in rows)),
        "items": [
            {
                "category": row[0],
                "subcategory": row[1],
                "active_issues": int(row[2]),
                "severity_weight_sum": int(row[3] or 0),
            }
            for row in rows
        ],
    }


async def jurisdictions(
    db: AsyncSession, principal: Principal, *, include_demo: bool = False
) -> dict:
    scope = _scope(principal)
    conditions = [*scope]
    if not include_demo:
        conditions.append(Issue.is_demo.is_(False))
    rows = (
        await db.execute(
            select(
                Ward.id,
                Ward.name,
                func.count(Issue.id),
                func.sum(
                    case((Issue.status.in_(ACTIVE_STATUSES), 1), else_=0)
                ),
                func.avg(lat_expr(Issue.location)),
                func.avg(lon_expr(Issue.location)),
            )
            .join(Ward, Ward.id == Issue.ward_id)
            .where(*conditions)
            .group_by(Ward.id, Ward.name)
            .order_by(func.count(Issue.id).desc())
        )
    ).all()
    demo = int(
        await db.scalar(select(func.count(Issue.id)).where(*scope, Issue.is_demo.is_(True))) or 0
    )
    return {
        "meta": _meta(include_demo, demo, sum(int(row[2]) for row in rows)),
        "items": [
            {
                "ward_id": str(row[0]),
                "ward_name": row[1],
                "issues": int(row[2]),
                "active_issues": int(row[3] or 0),
                "center": {"lat": float(row[4]), "lon": float(row[5])}
                if row[4] is not None
                else None,
            }
            for row in rows
        ],
    }


async def departments(
    db: AsyncSession, principal: Principal, *, include_demo: bool = False
) -> dict:
    scope = _scope(principal)
    base = [*scope]
    if not include_demo:
        base.append(Issue.is_demo.is_(False))
    workload = {
        row[0]: int(row[1])
        for row in (
            await db.execute(
                select(Issue.department_id, func.count(Issue.id))
                .where(*base, Issue.status.in_(ACTIVE_STATUSES))
                .group_by(Issue.department_id)
            )
        ).all()
        if row[0] is not None
    }
    assignments = {
        (row[0], row[1]): int(row[2])
        for row in (
            await db.execute(
                select(
                    Department.id,
                    IssueAssignment.status,
                    func.count(IssueAssignment.id),
                )
                .join(Issue, Issue.id == IssueAssignment.issue_id)
                .join(Department, Department.id == Issue.department_id)
                .where(*base)
                .group_by(Department.id, IssueAssignment.status)
            )
        ).all()
    }
    dept_rows = (await db.execute(select(Department).order_by(Department.name))).scalars().all()
    demo = int(
        await db.scalar(select(func.count(Issue.id)).where(*scope, Issue.is_demo.is_(True))) or 0
    )
    items = []
    for department in dept_rows:
        if not principal.is_platform_admin and principal.city_id != department.city_id:
            continue
        items.append(
            {
                "department_id": str(department.id),
                "department_name": department.name,
                "active_issues": workload.get(department.id, 0),
                "pending_assignments": assignments.get(
                    (department.id, AssignmentStatus.PENDING), 0
                ),
                "accepted_assignments": assignments.get(
                    (department.id, AssignmentStatus.ACCEPTED), 0
                ),
            }
        )
    return {"meta": _meta(include_demo, demo, sum(i["active_issues"] for i in items)), "items": items}


async def resolution_times(
    db: AsyncSession, principal: Principal, *, include_demo: bool = False
) -> dict:
    scope = _scope(principal)
    conditions = [*scope, Issue.resolved_at.is_not(None)]
    if not include_demo:
        conditions.append(Issue.is_demo.is_(False))
    hours = func.extract("epoch", Issue.resolved_at - Issue.first_reported_at) / 3600.0
    rows = (
        await db.execute(
            select(Issue.category, func.avg(hours), func.count(Issue.id))
            .where(*conditions)
            .group_by(Issue.category)
        )
    ).all()
    return {
        "meta": _meta(include_demo, 0, sum(int(row[2]) for row in rows)),
        "items": [
            {
                "category": row[0],
                "resolved_issues": int(row[2]),
                "average_resolution_hours": round(float(row[1]), 2) if row[1] is not None else None,
            }
            for row in rows
        ],
    }


async def hotspots(
    db: AsyncSession, principal: Principal, *, include_demo: bool = False
) -> dict:
    scope = _scope(principal)
    conditions = [*scope, Issue.status.in_(ACTIVE_STATUSES)]
    if not include_demo:
        conditions.append(Issue.is_demo.is_(False))
    rows = (
        await db.execute(
            select(
                Ward.id,
                Ward.name,
                func.count(Issue.id),
                func.sum(SEVERITY_WEIGHT),
                func.avg(lat_expr(Issue.location)),
                func.avg(lon_expr(Issue.location)),
            )
            .join(Ward, Ward.id == Issue.ward_id)
            .where(*conditions)
            .group_by(Ward.id, Ward.name)
            .order_by(func.sum(SEVERITY_WEIGHT).desc(), func.count(Issue.id).desc())
            .limit(10)
        )
    ).all()
    return {
        "meta": _meta(include_demo, 0, sum(int(row[2]) for row in rows)),
        "items": [
            {
                "ward_id": str(row[0]),
                "ward_name": row[1],
                "active_issues": int(row[2]),
                "severity_weight_sum": int(row[3] or 0),
                "center": {"lat": float(row[4]), "lon": float(row[5])}
                if row[4] is not None
                else None,
            }
            for row in rows
        ],
    }


async def budget_utilization(
    db: AsyncSession, principal: Principal, *, include_demo: bool = False
) -> dict:
    scope = _scope(principal)
    conditions = []
    if not principal.is_platform_admin:
        conditions.append(RepairPlan.city_id == principal.city_id)
    if not include_demo:
        conditions.append(RepairPlan.is_demo.is_(False))
    plans = (
        await db.execute(select(RepairPlan).where(*conditions))
    ).scalars().all()
    return {
        "meta": _meta(include_demo, 0, len(plans)),
        "plans": [
            {
                "plan_id": str(plan.id),
                "name": plan.name,
                "budget": float(plan.budget),
                "estimated_cost": float(plan.total_estimated_cost),
                "remaining_budget": float(plan.remaining_budget),
                "solver_status": plan.solver_status,
                "status": plan.status.value,
                "is_demo": plan.is_demo,
            }
            for plan in plans
        ],
        "totals": {
            "plans": len(plans),
            "budget": round(sum(float(plan.budget) for plan in plans), 2),
            "estimated_cost": round(sum(float(plan.total_estimated_cost) for plan in plans), 2),
            "utilization_ratio": round(
                sum(float(plan.total_estimated_cost) for plan in plans)
                / sum(float(plan.budget) for plan in plans),
                4,
            )
            if sum(float(plan.budget) for plan in plans)
            else 0.0,
            "note": "Costs are user-provided estimates, never fabricated by the platform.",
        },
    }


async def accessibility_improvements(
    db: AsyncSession, principal: Principal, *, include_demo: bool = False
) -> dict:
    scope = _scope(principal)
    conditions = [*scope]
    if not include_demo:
        conditions.append(Issue.is_demo.is_(False))
    verified_count = int(
        await db.scalar(
            select(func.count(func.distinct(VerificationEvent.issue_id)))
            .join(Issue, Issue.id == VerificationEvent.issue_id)
            .where(*conditions, VerificationEvent.outcome == VerificationOutcome.VERIFIED_RESOLVED)
        )
        or 0
    )
    resolved_edge_links = int(
        await db.scalar(
            select(func.count(IssueEdgeLink.id))
            .join(Issue, Issue.id == IssueEdgeLink.issue_id)
            .where(*conditions, Issue.status == IssueStatus.RESOLVED)
        )
        or 0
    )
    simulation_conditions = []
    if not principal.is_platform_admin:
        simulation_conditions.append(SimulationResult.city_id == principal.city_id)
    simulations = (
        await db.execute(select(SimulationResult).where(*simulation_conditions))
    ).scalars().all()
    simulated_score = sum(
        float((simulation.metrics or {}).get("benefit_score", 0.0)) for simulation in simulations
    )
    newly_reachable = 0
    for simulation in simulations:
        for profile in (simulation.metrics or {}).get("profiles", {}).values():
            newly_reachable += len(profile.get("newly_reachable_destinations", []))
    return {
        "meta": _meta(include_demo, 0, len(simulations)),
        "recorded": {
            "verified_resolved_issues": verified_count,
            "resolved_issues_with_edge_links": resolved_edge_links,
            "note": "Recorded counts come from human verification decisions.",
        },
        "simulated": {
            "simulations": len(simulations),
            "summed_benefit_score": round(simulated_score, 3),
            "newly_reachable_destination_observations": newly_reachable,
            "note": "SIMULATED: these values are hypothetical graph-model outcomes, not recorded repairs.",
        },
    }


async def sla_summary(db: AsyncSession, principal: Principal) -> dict:
    scope = _scope(principal)
    now = datetime.now(timezone.utc)
    base = [IssueAssignment.status.in_([AssignmentStatus.PENDING, AssignmentStatus.ACCEPTED])]
    in_scope = (
        await db.execute(
            select(
                func.count(IssueAssignment.id),
                func.sum(
                    case(
                        (
                            IssueAssignment.sla_due_at < now,
                            1,
                        ),
                        else_=0,
                    )
                ),
                func.sum(case((IssueAssignment.status == AssignmentStatus.PENDING, 1), else_=0)),
                func.sum(case((IssueAssignment.status == AssignmentStatus.ACCEPTED, 1), else_=0)),
            )
            .join(Issue, Issue.id == IssueAssignment.issue_id)
            .where(*base, *scope)
        )
    ).first()
    return {
        "active_assignments": int(in_scope[0] or 0) if in_scope else 0,
        "overdue_assignments": int(in_scope[1] or 0) if in_scope else 0,
        "pending_assignments": int(in_scope[2] or 0) if in_scope else 0,
        "accepted_assignments": int(in_scope[3] or 0) if in_scope else 0,
        "note": "Service-level targets are internal configurable targets, not legal deadlines.",
    }
