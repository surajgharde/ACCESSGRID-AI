"""Authentication, session, CSRF and role-escalation tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from httpx import AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.identity import Session
from tests.utils import TEST_PASSWORD, auth_headers, get_csrf, login, register


async def test_register_requires_csrf(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "no-csrf@example.com",
            "password": TEST_PASSWORD,
            "full_name": "No CSRF",
        },
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_FAILED"


async def test_register_login_me_logout(client: AsyncClient) -> None:
    token = await register(client, "newcitizen@example.com", full_name="New Citizen")
    assert token
    me = await client.get("/api/v1/auth/me")
    assert me.status_code == 200, me.text
    body = me.json()
    assert body["roles"] == ["CITIZEN"]
    assert body["email"] == "newcitizen@example.com"

    logout = await client.post("/api/v1/auth/logout", headers=auth_headers(token))
    assert logout.status_code == 200
    after = await client.get("/api/v1/auth/me")
    assert after.status_code == 401


async def test_register_rejects_role_escalation_fields(client: AsyncClient) -> None:
    token = await get_csrf(client)
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "sneaky@example.com",
            "password": TEST_PASSWORD,
            "full_name": "Sneaky User",
            "roles": ["PLATFORM_ADMIN"],
        },
        headers={"X-CSRF-Token": token},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_duplicate_email_conflict(client: AsyncClient) -> None:
    await register(client, "duplicate@example.com")
    second = await get_csrf(client)
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "duplicate@example.com",
            "password": TEST_PASSWORD,
            "full_name": "Duplicate User",
        },
        headers={"X-CSRF-Token": second},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EMAIL_IN_USE"


async def test_invalid_credentials_are_generic(client: AsyncClient) -> None:
    token = await get_csrf(client)
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": "citizen@example.com", "password": "wrong-password"},
        headers={"X-CSRF-Token": token},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert response.json()["error"]["message"] == "Invalid email or password"


async def test_csrf_header_must_match_cookie(client: AsyncClient) -> None:
    token = await login(client, "citizen@example.com")
    response = await client.put(
        "/api/v1/auth/mobility-profile",
        json={"profile_type": "GENERAL", "preferences": {}},
        headers={"X-CSRF-Token": "forged-token"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_FAILED"

    response = await client.put(
        "/api/v1/auth/mobility-profile",
        json={"profile_type": "GENERAL", "preferences": {"avoid_stairs": True}},
        headers=auth_headers(token),
    )
    assert response.status_code == 200, response.text


async def test_session_expiry(client: AsyncClient, db: AsyncSession) -> None:
    token = await login(client, "citizen@example.com")
    me = await client.get("/api/v1/auth/me")
    assert me.status_code == 200
    await db.execute(
        update(Session).values(
            expires_at=datetime.now(timezone.utc) - timedelta(minutes=1)
        )
    )
    await db.commit()
    expired = await client.get("/api/v1/auth/me")
    assert expired.status_code == 401


async def test_session_idle_timeout(client: AsyncClient, db: AsyncSession) -> None:
    token = await login(client, "citizen@example.com")
    await db.execute(
        update(Session).values(
            last_seen_at=datetime.now(timezone.utc) - timedelta(days=2),
            expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        )
    )
    await db.commit()
    response = await client.get("/api/v1/auth/me")
    assert response.status_code == 401


async def test_citizen_cannot_use_admin_endpoint(client: AsyncClient) -> None:
    token = await login(client, "citizen@example.com")
    response = await client.get("/api/v1/admin/users")
    assert response.status_code == 403


async def test_officer_cannot_provision_users(client: AsyncClient) -> None:
    token = await login(client, "officer@example.com")
    response = await client.get("/api/v1/admin/users")
    assert response.status_code == 403


async def test_password_policy_rejects_weak_password(client: AsyncClient) -> None:
    token = await get_csrf(client)
    response = await client.post(
        "/api/v1/auth/register",
        json={"email": "weak@example.com", "password": "weak", "full_name": "Weak Password"},
        headers={"X-CSRF-Token": token},
    )
    assert response.status_code == 422


async def test_rate_limiter_blocks_after_limit() -> None:
    from app.core.rate_limit import rate_limiter

    await rate_limiter.reset()
    allowed, _ = await rate_limiter.check("unit-test-key", limit=2, window_seconds=60)
    assert allowed
    allowed, _ = await rate_limiter.check("unit-test-key", limit=2, window_seconds=60)
    assert allowed
    allowed, retry_after = await rate_limiter.check(
        "unit-test-key", limit=2, window_seconds=60
    )
    assert not allowed
    assert retry_after >= 1


async def test_login_requires_matching_signed_csrf_header(client: AsyncClient) -> None:
    token = await get_csrf(client)
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": "citizen@example.com", "password": TEST_PASSWORD},
        headers={"X-CSRF-Token": "wrong-token"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_FAILED"
    assert token


async def test_register_rejects_forged_csrf_cookie(client: AsyncClient) -> None:
    client.cookies.set("accessgrid_csrf", "forged")
    response = await client.post(
        "/api/v1/auth/register",
        json={"email": "forged@example.com", "password": TEST_PASSWORD, "full_name": "Test User"},
        headers={"X-CSRF-Token": "forged"},
    )
    assert response.status_code == 403
