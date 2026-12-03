"""Pedestrian route planning, alternatives and accessibility summaries."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Principal, get_optional_principal
from app.core.errors import NotFoundError
from app.db.session import get_db
from app.models.geospatial import RouteSnapshot
from app.models.reporting import Issue
from app.routing.engine import plan_alternatives, plan_routes
from app.routing.impact import compute_accessibility_summary, compute_issue_mobility_impact
from app.schemas.routing import (
    AccessibilitySummaryOut,
    AlternativesResponse,
    MobilityImpactOut,
    RoutePlanRequest,
    RoutePlanResponse,
)
from app.services import issues as issue_service

router = APIRouter(tags=["routing and impact"])


async def _save_snapshot(
    db: AsyncSession,
    *,
    user_id: uuid.UUID | None,
    profile: str,
    route_kind: str,
    origin,
    destination,
    request: dict,
    result: dict,
    distance: float | None,
) -> None:
    snapshot = RouteSnapshot(
        user_id=user_id,
        mobility_profile=profile,
        route_kind=route_kind,
        origin=origin.to_ewkt(),
        destination=destination.to_ewkt(),
        request=request,
        result=result,
        distance_m=distance,
    )
    db.add(snapshot)
    await db.commit()


@router.post("/routes/plan", response_model=RoutePlanResponse)
async def plan_route(
    payload: RoutePlanRequest,
    principal: Principal | None = Depends(get_optional_principal),
    db: AsyncSession = Depends(get_db),
) -> RoutePlanResponse:
    result = await plan_routes(
        db,
        origin=payload.origin,
        destination=payload.destination,
        profile=payload.profile,
        preferences=payload.preferences,
        city_id=payload.city_id,
        include_alternatives=True,
    )
    await _save_snapshot(
        db,
        user_id=principal.id if principal else None,
        profile=payload.profile.value,
        route_kind="RECOMMENDED" if result.recommended else "NO_ROUTE",
        origin=payload.origin,
        destination=payload.destination,
        request=payload.model_dump(mode="json"),
        result=result.model_dump(mode="json"),
        distance=result.recommended.distance_m if result.recommended else None,
    )
    return result


@router.post("/routes/alternatives", response_model=AlternativesResponse)
async def alternatives(
    payload: RoutePlanRequest,
    principal: Principal | None = Depends(get_optional_principal),
    db: AsyncSession = Depends(get_db),
) -> AlternativesResponse:
    result = await plan_alternatives(
        db,
        origin=payload.origin,
        destination=payload.destination,
        profile=payload.profile,
        preferences=payload.preferences,
        city_id=payload.city_id,
    )
    await _save_snapshot(
        db,
        user_id=principal.id if principal else None,
        profile=payload.profile.value,
        route_kind="ALTERNATIVES",
        origin=payload.origin,
        destination=payload.destination,
        request=payload.model_dump(mode="json"),
        result=result.model_dump(mode="json"),
        distance=result.routes[0].distance_m if result.routes else None,
    )
    return result


@router.get("/issues/{issue_id}/mobility-impact", response_model=MobilityImpactOut)
async def mobility_impact(
    issue_id: uuid.UUID, db: AsyncSession = Depends(get_db)
) -> MobilityImpactOut:
    issue = await db.get(Issue, issue_id)
    if issue is None or not issue.is_public:
        raise NotFoundError("Issue not found")
    result = await compute_issue_mobility_impact(db, issue)
    return MobilityImpactOut(
        issue_id=issue.id,
        available=result["available"],
        reason=result.get("reason"),
        profiles=result.get("profiles", {}),
        observed_facts=result.get("observed_facts", {}),
        modelled_estimates=result.get("modelled_estimates", {}),
        assumptions=result.get("assumptions", []),
    )


@router.get("/areas/{ward_id}/accessibility-summary", response_model=AccessibilitySummaryOut)
async def accessibility_summary(
    ward_id: uuid.UUID, db: AsyncSession = Depends(get_db)
) -> AccessibilitySummaryOut:
    result = await compute_accessibility_summary(db, ward_id)
    return AccessibilitySummaryOut(
        ward_id=result.get("ward_id", ward_id),
        ward_name=result.get("ward_name"),
        city_id=result.get("city_id"),
        available=result.get("available", False),
        reason=result.get("reason"),
        profiles=result.get("profiles", {}),
        active_issue_count=result.get("active_issue_count", 0),
        assumptions=result.get("assumptions", []),
    )
