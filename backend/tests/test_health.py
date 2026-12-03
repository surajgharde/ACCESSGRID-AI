"""Foundation health and error-contract tests."""

from __future__ import annotations

from httpx import AsyncClient


async def test_health(client: AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"]


async def test_ready_checks_database_and_extensions(client: AsyncClient) -> None:
    response = await client.get("/ready")
    body = response.json()
    assert response.status_code == 200, body
    assert body["checks"]["database"]["ok"] is True
    assert "postgis" in body["checks"]["database"]["extensions"]
    assert "vector" in body["checks"]["database"]["extensions"]
    assert body["checks"]["storage"]["ok"] is True


async def test_error_envelope_for_validation(client: AsyncClient) -> None:
    response = await client.get("/api/v1/issues?bbox=not-a-bbox")
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] in {"VALIDATION_ERROR", "INVALID_BBOX"}
    assert body["error"]["request_id"]
    assert response.headers.get("X-Request-ID")


async def test_unknown_route_uses_error_envelope(client: AsyncClient) -> None:
    response = await client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    assert response.json()["error"]["code"] in {"HTTP_ERROR", "NOT_FOUND"}
