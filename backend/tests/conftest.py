"""Pytest configuration and isolated database fixtures.

Tests run against TEST_DATABASE_URL (a dedicated database). The development
database is never touched.
"""

from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

# Load only the test DSN; never fall back to the application database.
from dotenv import dotenv_values

_ROOT = Path(__file__).resolve().parents[2]
_test_env = {**dotenv_values(_ROOT / ".env"), **dotenv_values(_ROOT / "backend/.env")}
_test_dsn = os.environ.get("TEST_DATABASE_URL") or _test_env.get("TEST_DATABASE_URL") or (
    "postgresql+asyncpg://accessgrid:accessgrid@localhost:5432/accessgrid_test"
)

# MUST be set before application modules import settings.
os.environ.update(
    {
        "ENVIRONMENT": "test",
        "SECRET_KEY": "test-secret-key-not-for-production",
        "DATABASE_URL": _test_dsn,
        "TEST_DATABASE_URL": _test_dsn,
        "AI_MODE": "test",
        "STORAGE_BACKEND": "memory",
        "TASK_DISPATCH": "inline",
        "REDIS_ENABLED": "false",
        "COOKIE_SECURE": "false",
        "SEED_DEMO_DATA": "false",
        "LOG_LEVEL": "WARNING",
        "AUTH_RATE_LIMIT_PER_MINUTE": "1000",
        "GENERAL_RATE_LIMIT_PER_MINUTE": "10000",
    }
)

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import rate_limiter
from app.core.redis import reset_redis_state
from app.core.security import hash_password
from app.db.session import get_engine, get_session_factory
from app.main import app
from app.models.enums import RoleCode
from app.models.government import (
    City,
    Department,
    DepartmentIssueRule,
    Jurisdiction,
    Officer,
    Ward,
)
from app.models.identity import Role, User, UserRole
from app.services.auth import bootstrap_roles
from app.services.events import reset_broker
from app.services.storage import reset_storage_cache

BACKEND_DIR = Path(__file__).resolve().parents[1]
TEST_PASSWORD = "TestPassword!123"
PASSWORD_HASH = hash_password(TEST_PASSWORD)

CITY_POLYGON = (
    "SRID=4326;POLYGON((73.75 18.42,73.95 18.42,73.95 18.60,73.75 18.60,73.75 18.42))"
)
WARD_POLYGON = (
    "SRID=4326;POLYGON((73.78 18.48,73.84 18.48,73.84 18.54,73.78 18.54,73.78 18.48))"
)


@dataclass
class BaseData:
    city: City
    ward: Ward
    jurisdiction: Jurisdiction
    departments: dict[str, Department]
    users: dict[str, User]
    officers: dict[str, Officer]


@pytest.fixture(scope="session", autouse=True)
def migrate_database() -> None:
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        env=os.environ.copy(),
        check=True,
        capture_output=True,
    )


async def _truncate_all() -> None:
    engine = get_engine()
    async with engine.begin() as connection:
        result = await connection.execute(
            text(
                "SELECT tablename FROM pg_tables WHERE schemaname='public' "
                "AND tablename NOT IN ('alembic_version','spatial_ref_sys')"
            )
        )
        tables = [row[0] for row in result.all()]
        if tables:
            joined = ", ".join(f'"{name}"' for name in tables)
            await connection.execute(text(f"TRUNCATE TABLE {joined} RESTART IDENTITY CASCADE"))


async def _seed_base() -> BaseData:
    factory = get_session_factory()
    async with factory() as db:
        await bootstrap_roles(db)
        city = City(
            name="Test City",
            state="Maharashtra",
            country="India",
            code="TESTCITY",
            boundary=CITY_POLYGON,
            center_lat=18.52,
            center_lon=73.85,
            is_demo=False,
        )
        db.add(city)
        await db.flush()
        ward = Ward(
            city_id=city.id,
            name="Test Ward",
            code="W1",
            boundary=WARD_POLYGON,
            is_demo=False,
        )
        db.add(ward)
        await db.flush()
        jurisdiction = Jurisdiction(
            city_id=city.id,
            ward_id=ward.id,
            name="Test Jurisdiction",
            code="J1",
            boundary=WARD_POLYGON,
            is_demo=False,
        )
        db.add(jurisdiction)
        await db.flush()
        departments: dict[str, Department] = {}
        for code, name in [
            ("ROADS", "Roads"),
            ("PEDESTRIAN", "Pedestrian Infrastructure"),
            ("SANITATION", "Sanitation"),
            ("DRAINAGE", "Drainage"),
            ("PUBLIC_INFRA", "Public Infrastructure"),
        ]:
            department = Department(
                city_id=city.id, name=name, code=code, is_active=True, is_demo=False
            )
            db.add(department)
            await db.flush()
            departments[code] = department
        for category, code in [
            ("ROAD", "ROADS"),
            ("PEDESTRIAN", "PEDESTRIAN"),
            ("SANITATION", "SANITATION"),
            ("WATER_AND_DRAINAGE", "DRAINAGE"),
            ("PUBLIC_INFRASTRUCTURE", "PUBLIC_INFRA"),
        ]:
            db.add(
                DepartmentIssueRule(
                    city_id=city.id,
                    department_id=departments[code].id,
                    category=category,
                    priority=100,
                    is_active=True,
                )
            )
        role_map = {
            row.code: row.id for row in (await db.execute(select(Role))).scalars().all()
        }
        users: dict[str, User] = {}
        definitions = [
            ("citizen", "citizen@example.com", "Citizen One", RoleCode.CITIZEN),
            ("citizen2", "citizen2@example.com", "Citizen Two", RoleCode.CITIZEN),
            ("citizen3", "citizen3@example.com", "Citizen Three", RoleCode.CITIZEN),
            ("officer", "officer@example.com", "Officer One", RoleCode.MUNICIPAL_OFFICER),
            ("officer2", "officer2@example.com", "Officer Two", RoleCode.MUNICIPAL_OFFICER),
            ("admin", "admin@example.com", "Municipal Admin", RoleCode.MUNICIPAL_ADMIN),
            ("platform", "platform@example.com", "Platform Admin", RoleCode.PLATFORM_ADMIN),
        ]
        for key, email, name, role_code in definitions:
            user = User(
                email=email,
                password_hash=PASSWORD_HASH,
                full_name=name,
                is_active=True,
                is_demo=False,
            )
            db.add(user)
            await db.flush()
            db.add(UserRole(user_id=user.id, role_id=role_map[role_code.value]))
            users[key] = user
        officers: dict[str, Officer] = {}
        officer = Officer(
            user_id=users["officer"].id,
            department_id=departments["PEDESTRIAN"].id,
            jurisdiction_id=jurisdiction.id,
            employee_code="EMP-1",
            is_active=True,
        )
        officer2 = Officer(
            user_id=users["officer2"].id,
            department_id=departments["SANITATION"].id,
            jurisdiction_id=jurisdiction.id,
            employee_code="EMP-2",
            is_active=True,
        )
        admin_officer = Officer(
            user_id=users["admin"].id,
            department_id=departments["ROADS"].id,
            jurisdiction_id=None,
            employee_code="EMP-ADMIN",
            is_active=True,
        )
        db.add_all([officer, officer2, admin_officer])
        await db.commit()
        await db.refresh(city)
        await db.refresh(ward)
        await db.refresh(jurisdiction)
        for dept in departments.values():
            await db.refresh(dept)
        for user in users.values():
            await db.refresh(user)
        for item in (officer, officer2, admin_officer):
            await db.refresh(item)
        officers = {"officer": officer, "officer2": officer2, "admin": admin_officer}
        return BaseData(
            city=city,
            ward=ward,
            jurisdiction=jurisdiction,
            departments=departments,
            users=users,
            officers=officers,
        )


@pytest_asyncio.fixture(autouse=True)
async def database() -> BaseData:
    await _truncate_all()
    await reset_broker()
    await rate_limiter.reset()
    reset_redis_state()
    reset_storage_cache()
    data = await _seed_base()
    yield data


@pytest_asyncio.fixture
async def db() -> AsyncSession:
    factory = get_session_factory()
    async with factory() as session:
        yield session


@pytest_asyncio.fixture
async def client() -> AsyncClient:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as c:
        yield c


@pytest_asyncio.fixture
async def second_client() -> AsyncClient:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as c:
        yield c
