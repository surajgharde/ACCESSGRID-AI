"""Public issue and municipal lifecycle tests."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from httpx import AsyncClient

from app.models.enums import IssueCategory, IssueStatus, MediaType, Severity
from app.models.reporting import ReportMedia
from tests.factories import make_other_city, make_public_issue
from tests.utils import login


async def test_public_listing_filters_and_pagination(client: AsyncClient, db, database) -> None:
    for idx in range(3):
        await make_public_issue(
            db,
            database,
            title=f"Pothole {idx}",
            category=IssueCategory.ROAD,
            subcategory="pothole",
            severity=Severity.HIGH,
            lon=73.8100 + idx * 0.002,
            lat=18.5100 + idx * 0.002,
        )
    other = await make_public_issue(
        db,
        database,
        title="Garbage pile",
        category=IssueCategory.SANITATION,
        subcategory="garbage_accumulation",
        department_id=database.departments["SANITATION"].id,
        lon=73.8150,
        lat=18.5150,
    )
    await make_public_issue(
        db,
        database,
        title="Hidden rejected issue",
        status=IssueStatus.REJECTED,
        is_public=False,
    )

    all_issues = await client.get("/api/v1/issues?page=1&page_size=2")
    assert all_issues.status_code == 200, all_issues.text
    payload = all_issues.json()
    assert payload["pagination"]["total"] == 4
    assert len(payload["items"]) == 2
    assert payload["pagination"]["has_next"] is True

    filtered = await client.get("/api/v1/issues?category=SANITATION")
    assert filtered.status_code == 200
    assert filtered.json()["pagination"]["total"] == 1
    assert filtered.json()["items"][0]["id"] == str(other.id)

    bbox = await client.get("/api/v1/issues?bbox=73.79,18.50,73.8145,18.5145")
    assert bbox.status_code == 200
    assert bbox.json()["pagination"]["total"] == 3

    search = await client.get("/api/v1/issues?search=garbage")
    assert search.status_code == 200
    assert search.json()["pagination"]["total"] == 1


async def test_confirm_issue_is_idempotent(client: AsyncClient, db, database) -> None:
    issue = await make_public_issue(db, database, confirmation_count=2)
    await login(client, "citizen@example.com")
    first = await client.post(f"/api/v1/issues/{issue.id}/confirm", json={"comment": "Still there"})
    assert first.status_code == 200, first.text
    assert first.json()["confirmation_count"] == 3
    assert first.json()["already_confirmed"] is False
    second = await client.post(f"/api/v1/issues/{issue.id}/confirm", json={})
    assert second.status_code == 200
    assert second.json()["confirmation_count"] == 3
    assert second.json()["already_confirmed"] is True


async def test_private_issue_not_accessible_publicly(client: AsyncClient, db, database) -> None:
    issue = await make_public_issue(
        db, database, status=IssueStatus.PENDING_REVIEW, is_public=False
    )
    response = await client.get(f"/api/v1/issues/{issue.id}")
    assert response.status_code == 404


async def test_assignment_accept_and_officer_transitions(
    client: AsyncClient, second_client: AsyncClient, db, database
) -> None:
    issue = await make_public_issue(
        db,
        database,
        category=IssueCategory.PEDESTRIAN,
        subcategory="blocked_crossing",
        department_id=database.departments["PEDESTRIAN"].id,
    )

    await login(client, "admin@example.com")
    assigned = await client.post(
        f"/api/v1/authority/issues/{issue.id}/assign",
        json={
            "officer_id": str(database.officers["officer"].id),
            "reason": "Route hazard",
            "sla_days": 3,
        },
    )
    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["status"] == "PENDING"

    await login(second_client, "officer@example.com")
    assignments = await second_client.get("/api/v1/authority/assignments/me")
    assert assignments.status_code == 200, assignments.text
    assert assignments.json()["pagination"]["total"] == 1
    assignment_id = assignments.json()["items"][0]["id"]

    accepted = await second_client.post(
        f"/api/v1/authority/assignments/{assignment_id}/respond",
        json={"accept": True, "reason": "On it"},
    )
    assert accepted.status_code == 200, accepted.text
    status = await second_client.get(f"/api/v1/authority/issues/{issue.id}")
    assert status.json()["status"] == "ACKNOWLEDGED"

    in_progress = await second_client.post(
        f"/api/v1/authority/issues/{issue.id}/transition",
        json={"new_status": "IN_PROGRESS", "reason": "Work started"},
    )
    assert in_progress.status_code == 200, in_progress.text
    assert in_progress.json()["status"] == "IN_PROGRESS"

    missing_evidence = await second_client.post(
        f"/api/v1/authority/issues/{issue.id}/transition",
        json={"new_status": "RESOLUTION_SUBMITTED", "reason": "Done"},
    )
    assert missing_evidence.status_code == 422
    assert missing_evidence.json()["error"]["code"] == "COMPLETION_EVIDENCE_REQUIRED"

    media = ReportMedia(
        report_id=None,
        uploader_id=database.users["officer"].id,
        media_type=MediaType.IMAGE,
        mime_type="image/png",
        storage_key=f"authority/{uuid.uuid4().hex}.png",
        size_bytes=10,
        sha256="a" * 64,
        media_metadata={},
    )
    db.add(media)
    await db.commit()
    await db.refresh(media)

    submitted = await second_client.post(
        f"/api/v1/authority/issues/{issue.id}/transition",
        json={
            "new_status": "RESOLUTION_SUBMITTED",
            "reason": "Repair completed",
            "evidence_media_id": str(media.id),
        },
    )
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["status"] == "RESOLUTION_SUBMITTED"

    pending = await second_client.post(
        f"/api/v1/authority/issues/{issue.id}/transition",
        json={
            "new_status": "VERIFICATION_PENDING",
            "reason": "Sent for verification",
            "evidence_media_id": str(media.id),
        },
    )
    assert pending.status_code == 200, pending.text


async def test_invalid_lifecycle_transition_rejected(
    client: AsyncClient, db, database
) -> None:
    issue = await make_public_issue(
        db, database, status=IssueStatus.PENDING_REVIEW, is_public=False
    )
    await login(client, "admin@example.com")
    response = await client.post(
        f"/api/v1/authority/issues/{issue.id}/transition",
        json={"new_status": "RESOLVED", "reason": "Skip validation"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_STATUS_TRANSITION"


async def test_cross_city_isolation(client: AsyncClient, db, database) -> None:
    other_city, other_ward, other_jurisdiction, other_department = await make_other_city(db)
    other_issue = await make_public_issue(
        db,
        database,
        city_id=other_city.id,
        ward_id=other_ward.id,
        jurisdiction_id=other_jurisdiction.id,
        department_id=other_department.id,
        lat=18.51,
        lon=74.10,
    )

    await login(client, "officer@example.com")
    denied = await client.get(f"/api/v1/authority/issues/{other_issue.id}")
    assert denied.status_code == 404

    await login(client, "platform@example.com")
    allowed = await client.get(f"/api/v1/authority/issues/{other_issue.id}")
    assert allowed.status_code == 200, allowed.text


async def test_assignment_rejection_returns_issue_to_pool(
    client: AsyncClient, second_client: AsyncClient, db, database
) -> None:
    issue = await make_public_issue(
        db,
        database,
        category=IssueCategory.PEDESTRIAN,
        subcategory="blocked_crossing",
        department_id=database.departments["PEDESTRIAN"].id,
    )
    await login(client, "admin@example.com")
    await client.post(
        f"/api/v1/authority/issues/{issue.id}/assign",
        json={"officer_id": str(database.officers["officer"].id)},
    )
    await login(second_client, "officer@example.com")
    assignments = await second_client.get("/api/v1/authority/assignments/me")
    assignment_id = assignments.json()["items"][0]["id"]
    rejected = await second_client.post(
        f"/api/v1/authority/assignments/{assignment_id}/respond",
        json={"accept": False, "reason": "Not our department"},
    )
    assert rejected.status_code == 200, rejected.text
    body = await second_client.get(f"/api/v1/authority/issues/{issue.id}")
    assert body.json()["status"] == "PUBLISHED"


async def test_only_admin_can_assign(client: AsyncClient, db, database) -> None:
    issue = await make_public_issue(db, database)
    await login(client, "officer@example.com")
    response = await client.post(
        f"/api/v1/authority/issues/{issue.id}/assign",
        json={"officer_id": str(database.officers["officer"].id)},
    )
    assert response.status_code == 403


async def test_public_and_authority_payloads_do_not_leak_reporter(
    client: AsyncClient, db, database
) -> None:
    issue = await make_public_issue(db, database)
    public = await client.get(f"/api/v1/issues/{issue.id}")
    assert public.status_code == 200
    text = public.text
    assert "citizen@example.com" not in text
    assert "internal_reporters" not in text
    assert "priority_score" not in text

    await login(client, "admin@example.com")
    detail = await client.get(f"/api/v1/authority/issues/{issue.id}")
    assert detail.status_code == 200
    assert "priority_score" in detail.json()
