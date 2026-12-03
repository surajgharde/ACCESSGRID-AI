"""Administrative analytics endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Principal, require_admin
from app.db.session import get_db
from app.services import analytics as analytics_service

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/summary")
async def summary(
    include_demo: bool = Query(False),
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await analytics_service.summary(db, principal, include_demo=include_demo)


@router.get("/categories")
async def categories(
    include_demo: bool = Query(False),
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await analytics_service.categories(db, principal, include_demo=include_demo)


@router.get("/jurisdictions")
async def jurisdictions(
    include_demo: bool = Query(False),
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await analytics_service.jurisdictions(db, principal, include_demo=include_demo)


@router.get("/departments")
async def departments(
    include_demo: bool = Query(False),
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await analytics_service.departments(db, principal, include_demo=include_demo)


@router.get("/resolution-times")
async def resolution_times(
    include_demo: bool = Query(False),
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await analytics_service.resolution_times(db, principal, include_demo=include_demo)


@router.get("/hotspots")
async def hotspots(
    include_demo: bool = Query(False),
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await analytics_service.hotspots(db, principal, include_demo=include_demo)


@router.get("/budget-utilization")
async def budget_utilization(
    include_demo: bool = Query(False),
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await analytics_service.budget_utilization(db, principal, include_demo=include_demo)


@router.get("/accessibility-improvements")
async def accessibility_improvements(
    include_demo: bool = Query(False),
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await analytics_service.accessibility_improvements(
        db, principal, include_demo=include_demo
    )
