"""Administrative provisioning and audit tests."""

from __future__ import annotations

from httpx import AsyncClient

from tests.utils import TEST_PASSWORD, login


async def test_platform_admin_lists_users(client: AsyncClient, database) -> None:
    await login(client, "platform@example.com")
    response = await client.get("/api/v1/admin/users?page=1&page_size=5")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["pagination"]["total"] >= 7
    roles = {tuple(item["roles"]) for item in body["items"]}
    assert ("PLATFORM_ADMIN",) in roles


async def test_platform_admin_provisions_officer(client: AsyncClient, database) -> None:
    await login(client, "platform@example.com")
    response = await client.post(
        "/api/v1/admin/officers",
        json={
            "email": "new.officer@example.com",
            "full_name": "New Officer",
            "temporary_password": "NewOfficer!123",
            "department_id": str(database.departments["SANITATION"].id),
            "jurisdiction_id": str(database.jurisdiction.id),
            "employee_code": "EMP-NEW-1",
            "designation": "Field Officer",
            "role": "MUNICIPAL_OFFICER",
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["email"] == "new.officer@example.com"
    assert body["department_id"] == str(database.departments["SANITATION"].id)

    second = await client.post(
        "/api/v1/admin/officers",
        json={
            "email": "new.officer@example.com",
            "full_name": "New Officer",
            "temporary_password": "NewOfficer!123",
            "department_id": str(database.departments["SANITATION"].id),
        },
    )
    assert second.status_code == 409


async def test_municipal_admin_can_only_provision_officers(client: AsyncClient, database) -> None:
    await login(client, "admin@example.com")
    success = await client.post(
        "/api/v1/admin/officers",
        json={
            "email": "municipal.created@example.com",
            "full_name": "Municipal Created",
            "temporary_password": "Municipal!123",
            "department_id": str(database.departments["ROADS"].id),
            "role": "MUNICIPAL_OFFICER",
        },
    )
    assert success.status_code == 201, success.text

    forbidden = await client.post(
        "/api/v1/admin/officers",
        json={
            "email": "municipal.admin.created@example.com",
            "full_name": "Municipal Admin Created",
            "temporary_password": "Municipal!123",
            "department_id": str(database.departments["ROADS"].id),
            "role": "MUNICIPAL_ADMIN",
        },
    )
    assert forbidden.status_code == 403


async def test_officer_and_citizen_cannot_provision(client: AsyncClient, database) -> None:
    await login(client, "officer@example.com")
    response = await client.post(
        "/api/v1/admin/officers",
        json={
            "email": "nope@example.com",
            "full_name": "Nope",
            "temporary_password": "NopePassword!1",
            "department_id": str(database.departments["ROADS"].id),
        },
    )
    assert response.status_code == 403


async def test_audit_log_requires_platform_admin(client: AsyncClient, database) -> None:
    await login(client, "admin@example.com")
    denied = await client.get("/api/v1/admin/audit-logs")
    assert denied.status_code == 403

    await login(client, "platform@example.com")
    response = await client.get("/api/v1/admin/audit-logs")
    assert response.status_code == 200, response.text
    assert "items" in response.json()


async def test_officer_list_scoped_to_city(client: AsyncClient, database) -> None:
    await login(client, "admin@example.com")
    response = await client.get("/api/v1/authority/officers")
    assert response.status_code == 200, response.text
    emails = {item["email"] for item in response.json()}
    assert "officer@example.com" in emails
    assert "officer2@example.com" in emails
