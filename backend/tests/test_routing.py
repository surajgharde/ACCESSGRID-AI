"""Deterministic pedestrian routing, accessibility and impact tests."""

from __future__ import annotations

import time

from httpx import AsyncClient
from sqlalchemy import update

from app.models.enums import IssueCategory, IssueStatus, Severity
from app.models.reporting import Issue
from tests.factories import make_other_city
from tests.graph_fixtures import NODE_COORDS, seed_graph, seed_issue


def _loc(key: str) -> dict:
    lat, lon, _ = NODE_COORDS[key]
    return {"lat": lat, "lon": lon}


async def _plan(client: AsyncClient, origin: str, destination: str, profile: str, **extra) -> dict:
    response = await client.post(
        "/api/v1/routes/plan",
        json={
            "origin": _loc(origin),
            "destination": _loc(destination),
            "profile": profile,
            **extra,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


async def test_shortest_and_profile_aware_routes(client: AsyncClient, db, database) -> None:
    graph = await seed_graph(db, database)
    await seed_issue(db, database, graph)

    general = await _plan(client, "A", "H", "GENERAL")
    assert general["recommended"]["available"] is True
    assert general["baseline"]["available"] is True
    baseline_edges = {segment["edge_id"] for segment in general["baseline"]["segments"]}
    recommended_edges = {segment["edge_id"] for segment in general["recommended"]["segments"]}
    assert str(graph["edges"]["e-cd"].id) in baseline_edges
    assert str(graph["edges"]["e-cd"].id) not in recommended_edges
    assert general["recommended"]["avoided_barriers"] or any(
        "avoid" in line.lower() for line in general["recommended"]["explanation"]
    )
    assert general["alternative"]["available"] is True

    wheelchair = await _plan(client, "A", "H", "WHEELCHAIR")
    wheel_edges = {segment["edge_id"] for segment in wheelchair["recommended"]["segments"]}
    assert str(graph["edges"]["e-cd"].id) not in wheel_edges
    assert str(graph["edges"]["e-bs"].id) not in wheel_edges
    assert str(graph["edges"]["e-bm"].id) not in wheel_edges
    assert wheelchair["recommended"]["distance_m"] > (
        wheelchair["baseline"]["distance_m"] or 0
    )
    assert any("barrier" in line.lower() or "avoid" in line.lower() for line in wheelchair["recommended"]["explanation"])

    elderly = await _plan(client, "A", "H", "ELDERLY")
    assert elderly["recommended"]["available"] is True
    assert elderly["profile"] == "ELDERLY"


async def test_no_route_is_explicit(client: AsyncClient, db, database) -> None:
    graph = await seed_graph(db, database)
    isolated = await _plan(client, "A", "I", "GENERAL")
    assert isolated["recommended"] is None
    assert isolated["no_route_reason"]
    assert "No pedestrian route" in isolated["no_route_reason"]

    issue = await seed_issue(
        db,
        database,
        graph,
        edge_key="e-ax",
        title="Temporary obstruction",
        category=IssueCategory.ROAD,
        subcategory="road_obstruction",
        severity=Severity.HIGH,
    )
    blocked = await _plan(client, "A", "X", "GENERAL")
    assert blocked["recommended"] is None
    assert blocked["baseline"]["available"] is True
    assert "compatible" in blocked["no_route_reason"]


async def test_resolved_and_reopened_issue_recalculation(
    client: AsyncClient, db, database
) -> None:
    graph = await seed_graph(db, database)
    issue = await seed_issue(db, database, graph)

    before = await _plan(client, "A", "H", "GENERAL")
    assert str(graph["edges"]["e-cd"].id) not in {
        segment["edge_id"] for segment in before["recommended"]["segments"]
    }

    await db.execute(update(Issue).where(Issue.id == issue.id).values(status=IssueStatus.RESOLVED))
    await db.commit()
    resolved = await _plan(client, "A", "H", "GENERAL")
    assert str(graph["edges"]["e-cd"].id) in {
        segment["edge_id"] for segment in resolved["recommended"]["segments"]
    }

    await db.execute(update(Issue).where(Issue.id == issue.id).values(status=IssueStatus.REOPENED))
    await db.commit()
    reopened = await _plan(client, "A", "H", "GENERAL")
    assert str(graph["edges"]["e-cd"].id) not in {
        segment["edge_id"] for segment in reopened["recommended"]["segments"]
    }


async def test_missing_graph_and_unknown_snap(client: AsyncClient, db, database) -> None:
    other_city, _, _, _ = await make_other_city(db)
    response = await client.post(
        "/api/v1/routes/plan",
        json={
            "origin": {"lat": 18.51, "lon": 74.10},
            "destination": {"lat": 18.52, "lon": 74.11},
            "profile": "GENERAL",
            "city_id": str(other_city.id),
        },
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "NO_GRAPH_DATA"

    await seed_graph(db, database)
    far = await client.post(
        "/api/v1/routes/plan",
        json={
            "origin": {"lat": 18.45, "lon": 73.76},
            "destination": _loc("H"),
            "profile": "GENERAL",
            "city_id": str(database.city.id),
        },
    )
    assert far.status_code == 422
    assert far.json()["error"]["code"] == "NO_NEARBY_GRAPH_NODE"


async def test_mobility_impact_and_accessibility_summary(
    client: AsyncClient, db, database
) -> None:
    graph = await seed_graph(db, database)
    issue = await seed_issue(db, database, graph)

    impact = await client.get(f"/api/v1/issues/{issue.id}/mobility-impact")
    assert impact.status_code == 200, impact.text
    body = impact.json()
    assert body["available"] is True
    assert body["observed_facts"]["linked_edges"]
    assert "GENERAL" in body["profiles"]
    assert "WHEELCHAIR" in body["profiles"]
    general = body["profiles"]["GENERAL"]
    assert general["graph_components_after"] >= general["graph_components_before"]
    assert "note" in body["modelled_estimates"]
    assert body["assumptions"]

    summary = await client.get(f"/api/v1/areas/{database.ward.id}/accessibility-summary")
    assert summary.status_code == 200, summary.text
    summary_body = summary.json()
    assert summary_body["available"] is True
    assert summary_body["profiles"]["WHEELCHAIR"]["destination_count"] >= 4
    assert summary_body["active_issue_count"] >= 1


async def test_routing_performance_pilot(client: AsyncClient, db, database) -> None:
    graph = await seed_graph(db, database)
    await seed_issue(db, database, graph)
    started = time.perf_counter()
    for _ in range(5):
        response = await client.post(
            "/api/v1/routes/plan",
            json={
                "origin": _loc("A"),
                "destination": _loc("H"),
                "profile": "WHEELCHAIR",
            },
        )
        assert response.status_code == 200
    elapsed = (time.perf_counter() - started) / 5
    # Pilot graph is tiny; this guards against accidental pathological routing.
    assert elapsed < 2.0
