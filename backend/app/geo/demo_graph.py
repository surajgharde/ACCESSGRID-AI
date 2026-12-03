"""Load the reproducible synthetic demo pedestrian graph."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import REPO_ROOT, get_settings
from app.core.errors import NotFoundError, ValidationError
from app.models.enums import DestinationType, EdgeCondition, EdgeVerification, NodeType
from app.models.geospatial import EssentialDestination, GraphEdge, GraphNode
from app.models.government import City

logger = logging.getLogger(__name__)
DATASET = REPO_ROOT / "datasets" / "demo_graph.json"


def _point(lat: float, lon: float) -> str:
    return f"SRID=4326;POINT({lon} {lat})"


def _line(a: tuple[float, float], b: tuple[float, float]) -> str:
    return f"SRID=4326;LINESTRING({a[1]} {a[0]},{b[1]} {b[0]})"


async def load_demo_graph(db: AsyncSession, *, city_code: str | None = None) -> dict:
    settings = get_settings()
    code = city_code or settings.default_city_code
    city = await db.scalar(select(City).where(City.code == code))
    if city is None:
        raise NotFoundError(
            f"City {code} is not configured; run the database seed or create the city first.",
            code="CITY_NOT_CONFIGURED",
        )
    if not DATASET.exists():
        raise ValidationError("Demo graph fixture is missing", code="DEMO_GRAPH_MISSING")
    data = json.loads(DATASET.read_text())
    nodes: dict[str, GraphNode] = {}
    for index, item in enumerate(data["nodes"]):
        osm_id = -900_000 - index
        node = await db.scalar(
            select(GraphNode).where(GraphNode.city_id == city.id, GraphNode.osm_id == osm_id)
        )
        if node is None:
            node = GraphNode(
                city_id=city.id,
                osm_id=osm_id,
                name=item["name"],
                node_type=NodeType(item["type"]),
                location=_point(item["lat"], item["lon"]),
                is_demo=True,
                user_attributes={"source": "ACCESSGRID synthetic demo fixture"},
            )
            db.add(node)
            await db.flush()
        nodes[item["key"]] = node
    edges: dict[str, GraphEdge] = {}
    for item in data["edges"]:
        from_node = nodes[item["from"]]
        to_node = nodes[item["to"]]
        existing = await db.scalar(
            select(GraphEdge).where(
                GraphEdge.city_id == city.id,
                GraphEdge.from_node_id == from_node.id,
                GraphEdge.to_node_id == to_node.id,
                GraphEdge.name == item["key"],
            )
        )
        if existing is not None:
            edges[item["key"]] = existing
            continue
        from_node_data = next(n for n in data["nodes"] if n["key"] == item["from"])
        to_node_data = next(n for n in data["nodes"] if n["key"] == item["to"])
        edge = GraphEdge(
            city_id=city.id,
            from_node_id=from_node.id,
            to_node_id=to_node.id,
            name=item["key"],
            length_m=item["length_m"],
            geometry=_line(
                (from_node_data["lat"], from_node_data["lon"]),
                (to_node_data["lat"], to_node_data["lon"]),
            ),
            condition=EdgeCondition(item["condition"]),
            width_m=item.get("width_m"),
            is_stairs=item.get("stairs"),
            has_ramp=item.get("has_ramp"),
            crossing_type=item.get("crossing"),
            verification_status=EdgeVerification.VERIFIED
            if item.get("verified")
            else EdgeVerification.UNVERIFIED,
            last_verified_at=datetime.now(timezone.utc)
            if item.get("verified")
            else None,
            is_demo=True,
            user_attributes={"source": "ACCESSGRID synthetic demo fixture"},
        )
        db.add(edge)
        await db.flush()
        edges[item["key"]] = edge
    destinations = 0
    for item in data["destinations"]:
        existing = await db.scalar(
            select(EssentialDestination).where(
                EssentialDestination.city_id == city.id,
                EssentialDestination.name == item["name"],
            )
        )
        if existing is not None:
            continue
        node = nodes[item["node"]]
        node_lat = next(n for n in data["nodes"] if n["key"] == item["node"])["lat"]
        node_lon = next(n for n in data["nodes"] if n["key"] == item["node"])["lon"]
        db.add(
            EssentialDestination(
                city_id=city.id,
                name=item["name"],
                destination_type=DestinationType(item["type"]),
                location=_point(node_lat, node_lon),
                node_id=node.id,
                address="Synthetic demo location",
                is_demo=True,
                user_attributes={"source": "ACCESSGRID synthetic demo fixture"},
            )
        )
        destinations += 1
    await db.commit()
    return {
        "city_id": str(city.id),
        "nodes": len(nodes),
        "edges": len(edges),
        "destinations_created": destinations,
        "note": "Synthetic demo graph only. Not real infrastructure and not OpenStreetMap data.",
    }
