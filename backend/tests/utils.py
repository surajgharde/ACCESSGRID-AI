"""HTTP test helpers."""

from __future__ import annotations

from httpx import AsyncClient

TEST_PASSWORD = "TestPassword!123"
CSRF_COOKIE = "accessgrid_csrf"


async def get_csrf(client: AsyncClient) -> str:
    response = await client.get("/api/v1/auth/csrf")
    assert response.status_code == 200, response.text
    return response.json()["csrf_token"]


async def login(client: AsyncClient, email: str, password: str = TEST_PASSWORD) -> str:
    token = await get_csrf(client)
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
        headers={"X-CSRF-Token": token},
    )
    assert response.status_code == 200, response.text
    client.headers["X-CSRF-Token"] = token
    return client.cookies.get(CSRF_COOKIE) or token


async def register(
    client: AsyncClient, email: str, password: str = TEST_PASSWORD, full_name: str = "Test User"
) -> str:
    token = await get_csrf(client)
    response = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": full_name},
        headers={"X-CSRF-Token": token},
    )
    assert response.status_code == 201, response.text
    client.headers["X-CSRF-Token"] = token
    return client.cookies.get(CSRF_COOKIE) or token


def auth_headers(token: str) -> dict[str, str]:
    return {"X-CSRF-Token": token}
