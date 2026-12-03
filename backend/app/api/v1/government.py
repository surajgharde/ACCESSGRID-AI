"""Public city, ward and department reference data."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.government import City, Department, Ward
from app.schemas.common import Page
from app.schemas.government import CityOut, DepartmentOut, WardOut

router = APIRouter(tags=["government structure"])


@router.get("/cities", response_model=list[CityOut])
async def list_cities(db: AsyncSession = Depends(get_db)) -> list[CityOut]:
    rows = (
        await db.execute(select(City).order_by(City.name))
    ).scalars().all()
    return [CityOut.model_validate(city) for city in rows]


@router.get("/wards", response_model=Page[WardOut])
async def list_wards(
    city_id: uuid.UUID | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> Page[WardOut]:
    conditions = []
    if city_id:
        conditions.append(Ward.city_id == city_id)
    from sqlalchemy import func

    total = await db.scalar(select(func.count(Ward.id)).where(*conditions))
    rows = (
        await db.execute(
            select(Ward)
            .where(*conditions)
            .order_by(Ward.name)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    return Page[WardOut].build(
        [WardOut.model_validate(ward) for ward in rows], page, page_size, int(total or 0)
    )


@router.get("/departments", response_model=list[DepartmentOut])
async def list_departments(
    city_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
) -> list[DepartmentOut]:
    conditions = [Department.is_active.is_(True)]
    if city_id:
        conditions.append(Department.city_id == city_id)
    rows = (
        await db.execute(select(Department).where(*conditions).order_by(Department.name))
    ).scalars().all()
    return [DepartmentOut.model_validate(department) for department in rows]
