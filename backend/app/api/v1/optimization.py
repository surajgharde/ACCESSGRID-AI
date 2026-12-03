"""Repair candidate, simulation and budget optimisation endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Principal, request_ip_hash, require_admin
from app.core.errors import ForbiddenError, NotFoundError, ValidationError
from app.db.session import get_db
from app.models.repair import RepairCandidate, RepairPlan, RepairPlanItem, SimulationResult
from app.models.reporting import Issue
from app.optimization.repair import (
    load_candidate_infos,
    optimise_repairs,
    persist_plan,
    run_simulation,
)
from app.schemas.authority import (
    RepairCandidateCreate,
    RepairCandidateOut,
    RepairPlanOut,
    RepairPlanRequest,
    SimulationOut,
    SimulationRequest,
)
from app.schemas.common import Page
from app.services import issues as issue_service
from app.services.audit import record_audit

router = APIRouter(prefix="/authority", tags=["repair optimisation"])


def _candidate_out(candidate: RepairCandidate, issue: Issue) -> RepairCandidateOut:
    return RepairCandidateOut(
        id=candidate.id,
        issue_id=issue.id,
        issue_reference=issue.public_reference,
        issue_title=issue.title,
        issue_severity=issue.severity.value,
        action=candidate.action,
        estimated_cost=float(candidate.estimated_cost)
        if candidate.estimated_cost is not None
        else None,
        currency=candidate.currency,
        cost_source=candidate.cost_source.value if candidate.cost_source else None,
        status=candidate.status,
        notes=candidate.notes,
        created_at=candidate.created_at,
        is_demo=issue.is_demo,
    )


def _simulation_out(result: SimulationResult) -> SimulationOut:
    return SimulationOut(
        id=result.id,
        name=result.name,
        status=result.status,
        profiles=result.profiles or [],
        candidate_ids=result.candidate_ids or [],
        metrics=result.metrics or {},
        solver_status=result.solver_status,
        duration_ms=result.duration_ms,
        error_message=result.error_message,
        created_at=result.created_at,
        is_demo=result.is_demo,
    )


@router.post("/repair-candidates", response_model=RepairCandidateOut, status_code=201)
async def create_repair_candidate(
    payload: RepairCandidateCreate,
    request: Request,
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> RepairCandidateOut:
    issue = await issue_service.get_issue_for_authority(db, payload.issue_id, principal)
    if payload.estimated_cost is not None and payload.cost_source is None:
        raise ValidationError(
            "A cost source is required when an estimated cost is supplied",
            code="COST_SOURCE_REQUIRED",
        )
    if payload.estimated_cost is None and payload.cost_source is not None:
        raise ValidationError(
            "A cost source without an estimated cost is not useful",
            code="COST_REQUIRED_FOR_SOURCE",
        )
    candidate = RepairCandidate(
        issue_id=issue.id,
        action=payload.action,
        estimated_cost=payload.estimated_cost,
        currency=payload.currency,
        cost_source=payload.cost_source,
        cost_provided_by=principal.id if payload.estimated_cost is not None else None,
        status="PROPOSED",
        notes=payload.notes,
        assumptions=payload.assumptions,
        created_by=principal.id,
    )
    db.add(candidate)
    await record_audit(
        db,
        action="REPAIR_CANDIDATE_CREATED",
        entity_type="repair_candidate",
        entity_id=candidate.id,
        actor_user_id=principal.id,
        after={
            "issue_id": str(issue.id),
            "action": payload.action,
            "estimated_cost": payload.estimated_cost,
            "cost_source": payload.cost_source.value if payload.cost_source else None,
        },
        request_id=getattr(request.state, "request_id", None),
        ip_hash=request_ip_hash(request),
    )
    await db.commit()
    await db.refresh(candidate)
    return _candidate_out(candidate, issue)


@router.get("/repair-candidates", response_model=list[RepairCandidateOut])
async def list_repair_candidates(
    issue_id: uuid.UUID | None = None,
    limit: int = Query(100, ge=1, le=500),
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[RepairCandidateOut]:
    conditions = []
    if issue_id:
        conditions.append(RepairCandidate.issue_id == issue_id)
    if not principal.is_platform_admin:
        conditions.append(Issue.city_id == principal.city_id)
    rows = (
        await db.execute(
            select(RepairCandidate, Issue)
            .join(Issue, Issue.id == RepairCandidate.issue_id)
            .where(*conditions)
            .order_by(RepairCandidate.created_at.desc())
            .limit(limit)
        )
    ).all()
    return [_candidate_out(candidate, issue) for candidate, issue in rows]


async def _validated_candidates(
    db: AsyncSession,
    *,
    candidate_ids: list[uuid.UUID],
    principal: Principal,
):
    infos = await load_candidate_infos(db, candidate_ids)
    city_ids = {info.issue.city_id for info in infos}
    if len(city_ids) != 1:
        raise ValidationError("All repair candidates must belong to one city", code="CROSS_CITY_PLAN")
    city_id = next(iter(city_ids))
    if not principal.is_platform_admin and principal.city_id != city_id:
        raise ForbiddenError("Repair candidates are outside your city scope")
    for info in infos:
        await issue_service.get_issue_for_authority(db, info.issue.id, principal)
    return infos, city_id


@router.post("/simulations", response_model=SimulationOut, status_code=201)
async def create_simulation(
    payload: SimulationRequest,
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> SimulationOut:
    infos, city_id = await _validated_candidates(
        db, candidate_ids=payload.candidate_ids, principal=principal
    )
    result, _metrics = await run_simulation(
        db,
        city_id=city_id,
        name=payload.name,
        candidate_infos=infos,
        profiles=payload.profiles,
        mobility_priorities=payload.mobility_priorities,
        destination_priorities=payload.destination_type_priorities,
        created_by=principal.id,
        is_demo=any(info.issue.is_demo for info in infos),
    )
    return _simulation_out(result)


@router.get("/simulations", response_model=Page[SimulationOut])
async def list_simulations(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> Page[SimulationOut]:
    from sqlalchemy import func

    conditions = []
    if not principal.is_platform_admin:
        conditions.append(SimulationResult.city_id == principal.city_id)
    total = await db.scalar(select(func.count(SimulationResult.id)).where(*conditions))
    rows = (
        await db.execute(
            select(SimulationResult)
            .where(*conditions)
            .order_by(SimulationResult.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    return Page[SimulationOut].build(
        [_simulation_out(row) for row in rows], page, page_size, int(total or 0)
    )


@router.get("/simulations/{simulation_id}", response_model=SimulationOut)
async def get_simulation(
    simulation_id: uuid.UUID,
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> SimulationOut:
    result = await db.get(SimulationResult, simulation_id)
    if result is None:
        raise NotFoundError("Simulation not found")
    if not principal.is_platform_admin and result.city_id != principal.city_id:
        raise NotFoundError("Simulation not found")
    return _simulation_out(result)


async def _plan_out(db: AsyncSession, plan: RepairPlan) -> RepairPlanOut:
    rows = (
        await db.execute(
            select(RepairPlanItem, RepairCandidate, Issue)
            .join(RepairCandidate, RepairCandidate.id == RepairPlanItem.candidate_id)
            .join(Issue, Issue.id == RepairCandidate.issue_id)
            .where(RepairPlanItem.plan_id == plan.id)
        )
    ).all()
    metrics = plan.metrics or {}
    return RepairPlanOut(
        id=plan.id,
        name=plan.name,
        budget=float(plan.budget),
        status=plan.status,
        objective=plan.objective,
        total_estimated_cost=float(plan.total_estimated_cost),
        remaining_budget=float(plan.remaining_budget),
        solver_status=plan.solver_status,
        optimality=metrics.get("optimality", ""),
        metrics=metrics.get("selected_metrics", {}),
        assumptions=plan.assumptions or {},
        created_at=plan.created_at,
        items=[
            {
                "candidate_id": item.candidate_id,
                "issue_id": issue.id,
                "issue_reference": issue.public_reference,
                "cost": float(item.cost),
                "included": item.included,
                "rationale": item.rationale,
                "marginal_benefit": item.marginal_benefit or {},
            }
            for item, _candidate, issue in rows
        ],
        baselines=metrics.get("baselines", {}),
    )


@router.post("/repair-plans", response_model=RepairPlanOut, status_code=201)
async def create_repair_plan(
    payload: RepairPlanRequest,
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> RepairPlanOut:
    infos, city_id = await _validated_candidates(
        db, candidate_ids=payload.candidate_ids, principal=principal
    )
    result = await optimise_repairs(
        db,
        city_id=city_id,
        candidate_infos=infos,
        budget=payload.budget,
        profiles=payload.profiles,
        mobility_priorities=payload.mobility_priorities,
        destination_priorities=payload.destination_type_priorities,
    )
    plan = await persist_plan(
        db,
        city_id=city_id,
        name=payload.name,
        budget=payload.budget,
        result=result,
        created_by=principal.id,
        profiles=payload.profiles,
        is_demo=any(info.issue.is_demo for info in infos),
    )
    return await _plan_out(db, plan)


@router.get("/repair-plans", response_model=Page[RepairPlanOut])
async def list_repair_plans(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> Page[RepairPlanOut]:
    from sqlalchemy import func

    conditions = []
    if not principal.is_platform_admin:
        conditions.append(RepairPlan.city_id == principal.city_id)
    total = await db.scalar(select(func.count(RepairPlan.id)).where(*conditions))
    rows = (
        await db.execute(
            select(RepairPlan)
            .where(*conditions)
            .order_by(RepairPlan.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    items = [await _plan_out(db, plan) for plan in rows]
    return Page[RepairPlanOut].build(items, page, page_size, int(total or 0))


@router.get("/repair-plans/{plan_id}", response_model=RepairPlanOut)
async def get_repair_plan(
    plan_id: uuid.UUID,
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> RepairPlanOut:
    plan = await db.get(RepairPlan, plan_id)
    if plan is None:
        raise NotFoundError("Repair plan not found")
    if not principal.is_platform_admin and plan.city_id != principal.city_id:
        raise NotFoundError("Repair plan not found")
    return await _plan_out(db, plan)


@router.post("/repair-plans/{plan_id}/approve", response_model=RepairPlanOut)
async def approve_repair_plan(
    plan_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> RepairPlanOut:
    plan = await db.get(RepairPlan, plan_id)
    if plan is None:
        raise NotFoundError("Repair plan not found")
    if not principal.is_platform_admin and plan.city_id != principal.city_id:
        raise NotFoundError("Repair plan not found")
    plan.status = "APPROVED"
    await record_audit(
        db,
        action="REPAIR_PLAN_APPROVED",
        entity_type="repair_plan",
        entity_id=plan.id,
        actor_user_id=principal.id,
        after={"status": "APPROVED", "total_estimated_cost": float(plan.total_estimated_cost)},
        request_id=getattr(request.state, "request_id", None),
        ip_hash=request_ip_hash(request),
    )
    await db.commit()
    await db.refresh(plan)
    return await _plan_out(db, plan)
