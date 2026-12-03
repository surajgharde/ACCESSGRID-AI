"""Additional endpoint coverage for reference data, alternatives and analytics."""

from __future__ import annotations

from httpx import AsyncClient

from app.models.enums import IssueCategory
from tests.factories import make_public_issue
from tests.graph_fixtures import NODE_COORDS, seed_graph, seed_issue
from tests.utils import login


def _loc(key: str) -> dict:
    lat, lon, _ = NODE_COORDS[key]
    return {"lat": lat, "lon": lon}


async def test_public_reference_and_timeline(client: AsyncClient, db, database) -> None:
    cities = await client.get("/api/v1/cities")
    assert cities.status_code == 200 and cities.json()
    wards = await client.get(f"/api/v1/wards?city_id={database.city.id}")
    assert wards.status_code == 200 and wards.json()["items"]
    departments = await client.get(f"/api/v1/departments?city_id={database.city.id}")
    assert departments.status_code == 200 and departments.json()

    issue = await make_public_issue(db, database)
    timeline = await client.get(f"/api/v1/issues/{issue.id}/timeline")
    assert timeline.status_code == 200
    assert isinstance(timeline.json(), list)
    assert "citizen_email" not in timeline.text


async def test_route_alternatives_endpoint(client: AsyncClient, db, database) -> None:
    graph = await seed_graph(db, database)
    await seed_issue(db, database, graph)
    response = await client.post(
        "/api/v1/routes/alternatives",
        json={"origin": _loc("A"), "destination": _loc("H"), "profile": "GENERAL"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["routes"]
    assert body["routes"][0]["kind"] in {"RECOMMENDED", "ALTERNATIVE"}

    summary = await client.get(f"/api/v1/areas/{database.ward.id}/accessibility-summary")
    assert summary.status_code == 200, summary.text
    assert summary.json()["available"] is True


async def test_all_analytics_endpoints(client: AsyncClient, db, database) -> None:
    await make_public_issue(db, database)
    await login(client, "admin@example.com")
    endpoints = [
        "/api/v1/analytics/summary",
        "/api/v1/analytics/categories",
        "/api/v1/analytics/jurisdictions",
        "/api/v1/analytics/departments",
        "/api/v1/analytics/resolution-times",
        "/api/v1/analytics/hotspots",
        "/api/v1/analytics/budget-utilization",
        "/api/v1/analytics/accessibility-improvements",
    ]
    for endpoint in endpoints:
        response = await client.get(endpoint)
        assert response.status_code == 200, (endpoint, response.text)
    status = await client.get("/api/v1/ai/status")
    assert status.status_code == 200
    assert status.json()["mode"] == "test"


async def test_repair_plan_listing_and_approval(client: AsyncClient, db, database) -> None:
    graph = await seed_graph(db, database)
    issue = await seed_issue(db, database, graph, title="Plan approval issue")
    await login(client, "admin@example.com")
    candidate = await client.post(
        "/api/v1/authority/repair-candidates",
        json={
            "issue_id": str(issue.id),
            "action": "Repair the crossing",
            "estimated_cost": 1000,
            "cost_source": "OFFICER_ESTIMATE",
        },
    )
    assert candidate.status_code == 201, candidate.text
    plan = await client.post(
        "/api/v1/authority/repair-plans",
        json={
            "name": "Listing test plan",
            "budget": 2000,
            "candidate_ids": [candidate.json()["id"]],
            "profiles": ["GENERAL"],
        },
    )
    assert plan.status_code == 201, plan.text
    plan_id = plan.json()["id"]
    listing = await client.get("/api/v1/authority/repair-plans")
    assert listing.status_code == 200
    assert any(item["id"] == plan_id for item in listing.json()["items"])
    approved = await client.post(f"/api/v1/authority/repair-plans/{plan_id}/approve")
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "APPROVED"


async def test_notification_read_all(client: AsyncClient, db, database) -> None:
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
        json={"officer_id": str(database.officers["officer"].id)},
    )
    assert assigned.status_code == 200, assigned.text
    await client.post("/api/v1/auth/logout")
    await login(client, "officer@example.com")
    before = await client.get("/api/v1/notifications/unread-count")
    assert before.json()["unread"] >= 1
    read_all = await client.post("/api/v1/notifications/read-all")
    assert read_all.status_code == 200
    after = await client.get("/api/v1/notifications/unread-count")
    assert after.json()["unread"] == 0


async def test_edge_link_confirmation(client: AsyncClient, db, database) -> None:
    from sqlalchemy import select
    from app.models.geospatial import IssueEdgeLink

    graph = await seed_graph(db, database)
    issue = await seed_issue(db, database, graph)
    link = (
        await db.execute(select(IssueEdgeLink).where(IssueEdgeLink.issue_id == issue.id))
    ).scalar_one()
    await login(client, "admin@example.com")
    rejected = await client.post(
        f"/api/v1/authority/issues/{issue.id}/edge-links/{link.id}/decision",
        json={"confirm": False, "notes": "Ambiguous match needs field confirmation"},
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["match_status"] == "REJECTED"
    confirmed = await client.post(
        f"/api/v1/authority/issues/{issue.id}/edge-links/{link.id}/decision",
        json={"confirm": True, "notes": "Confirmed against inspection photo"},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["match_status"] == "CONFIRMED"


async def test_admin_corrects_severity_and_location(client: AsyncClient, db, database) -> None:
    from sqlalchemy import select
    from app.models.operations import OutboxEvent

    issue = await make_public_issue(db, database, severity="MEDIUM")
    await login(client, "admin@example.com")
    response = await client.patch(
        f"/api/v1/authority/issues/{issue.id}",
        json={
            "severity": "HIGH",
            "location": {"lat": 18.5111, "lon": 73.8111},
            "address_text": "Corrected location",
            "reason": "Inspection corrected the reported position",
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["severity"] == "HIGH"
    public = await client.get(f"/api/v1/issues/{issue.id}")
    assert public.status_code == 200
    assert public.json()["severity"] == "HIGH"
    assert abs(public.json()["location"]["lat"] - 18.5111) < 1e-6
    events = (
        await db.execute(
            select(OutboxEvent).where(
                OutboxEvent.aggregate_id == issue.id,
                OutboxEvent.event_type == "issue.location_changed",
            )
        )
    ).scalars().all()
    assert events
    assert "citizen" not in str(events[0].payload).lower()
