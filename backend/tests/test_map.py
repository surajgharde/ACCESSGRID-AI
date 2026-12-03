"""Public map GeoJSON, SSE and privacy tests."""

from __future__ import annotations

import asyncio

import pytest
from httpx import AsyncClient

from app.models.enums import IssueStatus, Severity
from app.services.events import publish_public_event
from tests.factories import make_public_issue
from tests.graph_fixtures import seed_graph, seed_issue
from tests.utils import login


async def test_map_issues_are_public_only(client: AsyncClient, db, database) -> None:
    public_issue = await make_public_issue(
        db, database, title="Mapped pothole", severity=Severity.HIGH
    )
    private_issue = await make_public_issue(
        db,
        database,
        title="Pending review pothole",
        status=IssueStatus.PENDING_REVIEW,
        is_public=False,
    )
    response = await client.get("/api/v1/map/issues")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["type"] == "FeatureCollection"
    ids = {feature["properties"].get("id") for feature in body["features"]}
    assert str(public_issue.id) in ids
    assert str(private_issue.id) not in ids
    feature = next(f for f in body["features"] if f["properties"]["id"] == str(public_issue.id))
    assert feature["geometry"]["type"] == "Point"
    props = feature["properties"]
    assert props["category"] == "ROAD"
    assert props["severity"] == "HIGH"
    assert "confirmation_count" in props
    assert "public_media" in props
    assert "citizen" not in str(props).lower()

    filtered = await client.get("/api/v1/map/issues?severity=CRITICAL")
    assert filtered.status_code == 200
    assert filtered.json()["count"] == 0

    clustered = await client.get("/api/v1/map/issues?cluster=true&zoom=9")
    assert clustered.status_code == 200
    assert clustered.json()["clustered"] is True
    assert clustered.json()["features"][0]["properties"]["cluster"] is True


async def test_map_destinations_and_infrastructure(client: AsyncClient, db, database) -> None:
    await seed_graph(db, database)
    destinations = await client.get("/api/v1/map/destinations")
    assert destinations.status_code == 200, destinations.text
    body = destinations.json()
    assert body["count"] >= 4
    names = {feature["properties"]["name"] for feature in body["features"]}
    assert "Demo Hospital" in names

    infrastructure = await client.get("/api/v1/map/infrastructure")
    assert infrastructure.status_code == 200, infrastructure.text
    infra = infrastructure.json()
    assert infra["count"] >= 10
    edge = infra["features"][0]
    assert edge["geometry"]["type"] == "LineString"
    assert "condition" in edge["properties"]
    assert "verification_status" in edge["properties"]


async def test_bounding_box_filtering(client: AsyncClient, db, database) -> None:
    await make_public_issue(db, database, title="Inside", lat=18.5100, lon=73.8100)
    await make_public_issue(db, database, title="Outside", lat=18.5900, lon=73.9400)
    response = await client.get("/api/v1/map/issues?bbox=73.80,18.50,73.82,18.52")
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 1
    assert body["features"][0]["properties"]["title"] == "Inside"


async def test_event_broker_resynchronisation_and_multiple_clients(client: AsyncClient, db, database) -> None:
    from app.services.events import publish_public_event, reset_broker, subscribe_public_events

    await reset_broker()
    issue = await make_public_issue(db, database, title="Reconnect issue")
    first_id = await publish_public_event(
        "issue.created",
        {
            "event": "issue.created",
            "issue_id": str(issue.id),
            "category": "ROAD",
            "location": {"lat": 18.51, "lon": 73.81},
        },
    )
    second_id = await publish_public_event(
        "issue.confirmed",
        {
            "event": "issue.confirmed",
            "issue_id": str(issue.id),
            "category": "ROAD",
            "location": {"lat": 18.51, "lon": 73.81},
            "confirmation_count": 2,
        },
    )
    assert first_id and second_id

    # Reconnecting with Last-Event-ID replays only newer events.
    stream = subscribe_public_events(first_id)
    replayed = await asyncio.wait_for(anext(stream), timeout=2)
    assert replayed is not None
    assert replayed.id == second_id
    await stream.aclose()

    # Two clients receiving from the same cursor both synchronise.
    stream_a = subscribe_public_events(first_id)
    stream_b = subscribe_public_events(first_id)
    event_a = await asyncio.wait_for(anext(stream_a), timeout=2)
    event_b = await asyncio.wait_for(anext(stream_b), timeout=2)
    assert event_a is not None and event_b is not None
    assert event_a.id == event_b.id == second_id
    await stream_a.aclose()
    await stream_b.aclose()
    await reset_broker()


async def test_sse_event_filtering_and_public_payload_privacy(client: AsyncClient, db, database) -> None:
    from app.api.v1.map import _event_matches
    from app.schemas.common import BBox

    bbox = BBox(min_lon=73.80, min_lat=18.50, max_lon=73.82, max_lat=18.52)
    inside = {"category": "ROAD", "location": {"lat": 18.51, "lon": 73.81}}
    outside = {"category": "ROAD", "location": {"lat": 18.59, "lon": 73.94}}
    assert _event_matches(inside, bbox, "ROAD") is True
    assert _event_matches(outside, bbox, "ROAD") is False
    assert _event_matches(inside, bbox, "SANITATION") is False

    # Publication events must not contain reporter identity.
    issue = await make_public_issue(
        db, database, status=IssueStatus.PENDING_REVIEW, is_public=False
    )
    await login(client, "admin@example.com")
    approved = await client.post(
        f"/api/v1/moderation/issues/{issue.id}/decision",
        json={"approve": True, "reason": "Privacy test"},
    )
    assert approved.status_code == 200, approved.text
    from sqlalchemy import select
    from app.models.operations import OutboxEvent

    events = (
        await db.execute(
            select(OutboxEvent).where(OutboxEvent.aggregate_id == issue.id)
        )
    ).scalars().all()
    assert events
    assert "citizen" not in str([event.payload for event in events]).lower()
    assert "email" not in str([event.payload for event in events]).lower()
