"""Deterministic pedestrian-graph fixtures (no OSM network dependency)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import (
    DestinationType,
    EdgeCondition,
    EdgeIssueMatchStatus,
    EdgeVerification,
    IssueCategory,
    IssueStatus,
    LinkType,
    NodeType,
    Severity,
)
from app.models.geospatial import EssentialDestination, GraphEdge, GraphNode, IssueEdgeLink
from app.models.reporting import Issue

NODE_COORDS = {
    "A": (18.5000, 73.8000, "Residence"),
    "B": (18.5010, 73.8020, "Lane junction"),
    "C": (18.5020, 73.8040, "Crossing"),
    "D": (18.5030, 73.8060, "Hospital approach"),
    "H": (18.5045, 73.8080, "Hospital"),
    "S": (18.5060, 73.8005, "School"),
    "M": (18.5080, 73.8025, "Metro"),
    "X": (18.4990, 73.7990, "Pharmacy"),
    "I": (18.5095, 73.8095, "Isolated clinic"),
}

EDGE_DEFS = [
    ("e-ab", "A", "B", 220.0, EdgeCondition.GOOD, False, 2.0, None, True, "footpath"),
    ("e-bc", "B", "C", 210.0, EdgeCondition.FAIR, False, 1.8, True, True, "crosswalk"),
    ("e-cd", "C", "D", 250.0, EdgeCondition.POOR, False, 1.5, False, True, "crosswalk"),
    ("e-dh", "D", "H", 180.0, EdgeCondition.GOOD, False, 2.0, None, True, "footpath"),
    ("e-bs", "B", "S", 300.0, EdgeCondition.FAIR, True, 1.6, None, True, "footpath"),
    ("e-sm", "S", "M", 200.0, EdgeCondition.GOOD, False, 1.7, None, True, "footpath"),
    ("e-bm", "B", "M", 400.0, EdgeCondition.POOR, False, 0.9, None, True, "footpath"),
    ("e-cm", "C", "M", 360.0, EdgeCondition.GOOD, False, 1.6, True, True, "crosswalk"),
    ("e-mh", "M", "H", 300.0, EdgeCondition.UNKNOWN, False, None, None, False, "footpath"),
    ("e-ds", "D", "S", 280.0, EdgeCondition.UNKNOWN, False, None, None, False, None),
    ("e-ax", "A", "X", 160.0, EdgeCondition.GOOD, False, 1.5, None, True, "footpath"),
]


def _point(lat: float, lon: float) -> str:
    return f"SRID=4326;POINT({lon} {lat})"


def _line(a, b) -> str:
    return f"SRID=4326;LINESTRING({a[1]} {a[0]},{b[1]} {b[0]})"


async def seed_graph(db: AsyncSession, base) -> dict:
    nodes: dict[str, GraphNode] = {}
    for key, (lat, lon, name) in NODE_COORDS.items():
        node = GraphNode(
            city_id=base.city.id,
            osm_id=-abs(hash(key)) % 1_000_000,
            name=name,
            node_type=NodeType.DESTINATION if key in {"H", "S", "M", "X", "I"} else NodeType.JUNCTION,
            location=_point(lat, lon),
            is_demo=True,
            user_attributes={},
        )
        db.add(node)
        await db.flush()
        nodes[key] = node
    edges: dict[str, GraphEdge] = {}
    for key, from_key, to_key, length, condition, stairs, width, ramp, verified, crossing in EDGE_DEFS:
        edge = GraphEdge(
            city_id=base.city.id,
            from_node_id=nodes[from_key].id,
            to_node_id=nodes[to_key].id,
            name=key,
            length_m=length,
            geometry=_line(NODE_COORDS[from_key], NODE_COORDS[to_key]),
            surface="asphalt",
            condition=condition,
            width_m=width,
            is_stairs=stairs,
            has_ramp=ramp,
            crossing_type=crossing,
            verification_status=EdgeVerification.VERIFIED
            if verified
            else EdgeVerification.UNVERIFIED,
            last_verified_at=datetime.now(timezone.utc) if verified else None,
            is_demo=True,
            user_attributes={},
        )
        db.add(edge)
        await db.flush()
        edges[key] = edge
    destinations = {}
    for key, name, dest_type, node_key in [
        ("hospital", "Demo Hospital", DestinationType.HOSPITAL, "H"),
        ("school", "Demo School", DestinationType.SCHOOL, "S"),
        ("metro", "Demo Metro", DestinationType.METRO_STATION, "M"),
        ("pharmacy", "Demo Pharmacy", DestinationType.PHARMACY, "X"),
        ("isolated", "Isolated Clinic", DestinationType.OTHER, "I"),
    ]:
        lat, lon, _ = NODE_COORDS[node_key]
        destination = EssentialDestination(
            city_id=base.city.id,
            name=name,
            destination_type=dest_type,
            location=_point(lat, lon),
            node_id=nodes[node_key].id,
            is_demo=True,
            user_attributes={},
        )
        db.add(destination)
        destinations[key] = destination
    await db.commit()
    return {
        "nodes": nodes,
        "edges": edges,
        "destinations": destinations,
        "coords": NODE_COORDS,
    }


async def seed_issue(
    db: AsyncSession,
    base,
    graph: dict,
    *,
    edge_key: str = "e-cd",
    title: str = "Demo blocked crossing",
    category: IssueCategory = IssueCategory.PEDESTRIAN,
    subcategory: str = "blocked_crossing",
    severity: Severity = Severity.HIGH,
    status: IssueStatus = IssueStatus.PUBLISHED,
    is_public: bool = True,
    lat: float | None = None,
    lon: float | None = None,
    link: bool = True,
) -> Issue:
    if lat is None or lon is None:
        from_key = {
            "e-ab": "A", "e-bc": "B", "e-cd": "C", "e-dh": "D", "e-bs": "B",
            "e-sm": "S", "e-bm": "B", "e-cm": "C", "e-mh": "M", "e-ds": "D", "e-ax": "A",
        }.get(edge_key, "C")
        to_key = {
            "e-ab": "B", "e-bc": "C", "e-cd": "D", "e-dh": "H", "e-bs": "S",
            "e-sm": "M", "e-bm": "M", "e-cm": "M", "e-mh": "H", "e-ds": "S", "e-ax": "X",
        }.get(edge_key, "D")
        a = graph["coords"][from_key]
        b = graph["coords"][to_key]
        lat = (a[0] + b[0]) / 2
        lon = (a[1] + b[1]) / 2
    issue = Issue(
        public_reference=f"AGI-G-{uuid.uuid4().hex[:8].upper()}",
        title=title,
        description="Deterministic graph test issue.",
        category=category,
        subcategory=subcategory,
        severity=severity,
        status=status,
        is_public=is_public,
        city_id=base.city.id,
        ward_id=base.ward.id,
        jurisdiction_id=base.jurisdiction.id,
        department_id=base.departments["PEDESTRIAN"].id,
        location=_point(lat, lon),
        address_text="Test graph issue",
        first_reported_at=datetime.now(timezone.utc),
        confirmation_count=2,
        report_count=1,
        attributes={"duration": "TEMPORARY" if subcategory == "road_obstruction" else "PERSISTENT"},
        is_demo=True,
    )
    db.add(issue)
    await db.flush()
    if link and edge_key in graph["edges"]:
        db.add(
            IssueEdgeLink(
                issue_id=issue.id,
                edge_id=graph["edges"][edge_key].id,
                match_status=EdgeIssueMatchStatus.CONFIRMED,
                confidence=0.95,
                distance_m=1.0,
                notes="Deterministic test link",
            )
        )
    await db.commit()
    await db.refresh(issue)
    return issue
