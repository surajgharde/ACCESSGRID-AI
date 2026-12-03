"""Tests for the non-demo first-run bootstrap commands."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app.bootstrap import configure_city, ensure_platform_admin
from app.models.identity import Role, User, UserRole
from app.schemas.common import GeoPoint
from app.services.geo import resolve_location

BOUNDARY = (
    "SRID=4326;POLYGON((71.90 18.90,72.10 18.90,72.10 19.10,"
    "71.90 19.10,71.90 18.90))"
)


@pytest.mark.asyncio
async def test_create_platform_admin_is_idempotent(db) -> None:
    email = "first-admin@example.com"
    password = "BootstrapPassword!123"

    first = await ensure_platform_admin(
        email=email, password=password, full_name="First Admin"
    )
    assert first["created"] is True
    assert first["platform_admin_granted"] is True

    second = await ensure_platform_admin(
        email=email, password=password, full_name="First Admin"
    )
    assert second["created"] is False
    assert second["platform_admin_granted"] is False

    user = await db.scalar(select(User).where(User.email == email))
    assert user is not None and user.is_demo is False
    role = await db.scalar(select(Role).where(Role.code == "PLATFORM_ADMIN"))
    link = await db.scalar(
        select(UserRole).where(UserRole.user_id == user.id, UserRole.role_id == role.id)
    )
    assert link is not None


@pytest.mark.asyncio
async def test_init_city_creates_operational_configuration_idempotently(db) -> None:
    result = await configure_city(
        code="bootstrapcity",
        name="Bootstrap City",
        state="Test State",
        country="India",
        boundary_wkt=BOUNDARY,
        center_lat=19.0,
        center_lon=72.0,
    )
    assert result["city_created"] is True
    assert result["departments_created"] == 5
    assert result["routing_rules_created"] == 5

    again = await configure_city(
        code="BOOTSTRAPCITY",
        name="Bootstrap City",
        state="Test State",
        country="India",
        boundary_wkt=BOUNDARY,
        center_lat=19.0,
        center_lon=72.0,
    )
    assert again["city_id"] == result["city_id"]
    assert again["city_created"] is False
    assert again["departments_created"] == 0
    assert again["routing_rules_created"] == 0

    resolved = await resolve_location(db, GeoPoint(lat=19.0, lon=72.0))
    assert resolved is not None
    assert str(resolved.city_id) == result["city_id"]
    assert resolved.ward_id is not None
    assert resolved.jurisdiction_id is not None


@pytest.mark.asyncio
async def test_init_city_rejects_boundary_outside_centre(db) -> None:
    with pytest.raises(ValueError, match="centre must be inside"):
        await configure_city(
            code=f"BAD{uuid.uuid4().hex[:6].upper()}",
            name="Bad City",
            state="Test State",
            country="India",
            boundary_wkt=BOUNDARY,
            center_lat=20.0,
            center_lon=72.0,
        )
