"""Database factories for API tests."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import (
    IssueCategory,
    IssueStatus,
    ReportStatus,
    RoleCode,
    Severity,
)
from app.models.government import City, Department, Jurisdiction, Ward
from app.models.identity import Role, User, UserRole
from app.models.reporting import Issue, Report
from tests.conftest import PASSWORD_HASH


def point(lat: float, lon: float) -> str:
    return f"SRID=4326;POINT({lon} {lat})"


async def make_public_issue(
    db: AsyncSession,
    base,
    *,
    title: str = "Test pothole",
    category: IssueCategory = IssueCategory.ROAD,
    subcategory: str = "pothole",
    severity: Severity = Severity.MEDIUM,
    status: IssueStatus = IssueStatus.PUBLISHED,
    lat: float = 18.5100,
    lon: float = 73.8100,
    is_public: bool = True,
    department_id: uuid.UUID | None = None,
    city_id: uuid.UUID | None = None,
    ward_id: uuid.UUID | None = None,
    jurisdiction_id: uuid.UUID | None = None,
    confirmation_count: int = 1,
) -> Issue:
    issue = Issue(
        public_reference=f"AGI-T-{uuid.uuid4().hex[:8].upper()}",
        title=title,
        description="A test infrastructure issue description.",
        category=category,
        subcategory=subcategory,
        severity=severity,
        status=status,
        is_public=is_public,
        city_id=city_id or base.city.id,
        ward_id=ward_id if ward_id is not None else base.ward.id,
        jurisdiction_id=jurisdiction_id
        if jurisdiction_id is not None
        else base.jurisdiction.id,
        department_id=department_id or base.departments["ROADS"].id,
        location=point(lat, lon),
        address_text="Test address",
        first_reported_at=datetime.now(timezone.utc),
        confirmation_count=confirmation_count,
        report_count=1,
        attributes={},
    )
    db.add(issue)
    await db.commit()
    await db.refresh(issue)
    return issue


async def make_report(
    db: AsyncSession,
    *,
    citizen_id: uuid.UUID,
    base,
    description: str = "A large pothole on the road",
    status: ReportStatus = ReportStatus.DRAFT,
    lat: float = 18.5100,
    lon: float = 73.8100,
) -> Report:
    report = Report(
        citizen_id=citizen_id,
        status=status,
        description=description,
        language="en",
        location=point(lat, lon),
        address_text="Test address",
        gps_consent=True,
        city_id=base.city.id,
        ward_id=base.ward.id,
        jurisdiction_id=base.jurisdiction.id,
        submitted_at=datetime.now(timezone.utc) if status != ReportStatus.DRAFT else None,
        is_demo=False,
        attributes={},
    )
    db.add(report)
    await db.commit()
    await db.refresh(report)
    return report


async def make_second_city(base) -> tuple[City, Ward, Jurisdiction, Department]:
    """Factory used with an explicit session by the caller."""
    raise NotImplementedError("Use make_other_city with a session")


async def make_other_city(
    db: AsyncSession, *, code: str = "OTHERCITY"
) -> tuple[City, Ward, Jurisdiction, Department]:
    boundary = (
        "SRID=4326;POLYGON((74.00 18.42,74.20 18.42,74.20 18.60,74.00 18.60,74.00 18.42))"
    )
    city = City(
        name="Other City",
        state="Maharashtra",
        country="India",
        code=code,
        boundary=boundary,
        is_demo=False,
    )
    db.add(city)
    await db.flush()
    ward = Ward(city_id=city.id, name="Other Ward", code=f"{code}-W", boundary=boundary)
    db.add(ward)
    await db.flush()
    jurisdiction = Jurisdiction(
        city_id=city.id,
        ward_id=ward.id,
        name="Other Jurisdiction",
        code=f"{code}-J",
        boundary=boundary,
    )
    department = Department(
        city_id=city.id, name="Other Roads", code=f"{code}-ROADS", is_active=True
    )
    db.add_all([jurisdiction, department])
    await db.commit()
    for item in (city, ward, jurisdiction, department):
        await db.refresh(item)
    return city, ward, jurisdiction, department


async def make_user(
    db: AsyncSession, *, email: str, role: RoleCode, full_name: str = "Extra User"
) -> User:
    role_row = (
        await db.execute(select(Role).where(Role.code == role.value))
    ).scalar_one()
    user = User(
        email=email,
        password_hash=PASSWORD_HASH,
        full_name=full_name,
        is_active=True,
        is_demo=False,
    )
    db.add(user)
    await db.flush()
    db.add(UserRole(user_id=user.id, role_id=role_row.id))
    await db.commit()
    await db.refresh(user)
    return user
