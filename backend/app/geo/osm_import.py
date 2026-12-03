"""OpenStreetMap pedestrian-network import for a bounded pilot area.

This module requires the optional geospatial dependency set:

    pip install -r backend/requirements-geo.txt

OSMnx downloads public OSM data and respects the Overpass API usage policy.
Every imported edge is marked UNVERIFIED; missing sidewalk/ramp/width tags are
left unknown rather than assumed to exist.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ValidationError
from app.models.enums import DestinationType, EdgeCondition, EdgeVerification, NodeType
from app.models.geospatial import EssentialDestination, GraphEdge, GraphNode
from app.models.government import City
from app.services.geo import resolve_location

logger = logging.getLogger(__name__)


def _require_osmnx():
    try:
        import osmnx as ox
        import networkx as nx  # noqa: F401
    except ImportError as exc:  # pragma: no cover - optional dependency
        raise ValidationError(
            "OSMnx is not installed. Install requirements-geo.txt to import OpenStreetMap data.",
            code="OSMNX_MISSING",
        ) from exc
    return ox


def _graph_to_gdfs(ox, graph):
    if hasattr(ox, "convert") and hasattr(ox.convert, "graph_to_gdfs"):
        return ox.convert.graph_to_gdfs(graph, nodes=True, edges=True)
    return ox.graph_to_gdfs(graph, nodes=True, edges=True)


def _first(value: Any) -> Any:
    if isinstance(value, (list, tuple)):
        return value[0] if value else None
    return value


def _parse_width(value: Any) -> float | None:
    value = _first(value)
    if value is None:
        return None
    try:
        return float(str(value).lower().replace("m", "").split(";")[0].strip())
    except (ValueError, TypeError):
        return None


def _line_wkt(geometry) -> str | None:
    if geometry is None:
        return None
    if geometry.geom_type == "LineString":
        coords = list(geometry.coords)
    elif geometry.geom_type == "MultiLineString":
        coords = list(geometry.geoms[0].coords) if geometry.geoms else []
    else:
        return None
    if len(coords) < 2:
        return None
    body = ",".join(f"{lon} {lat}" for lon, lat in coords)
    return f"SRID=4326;LINESTRING({body})"


def _destination_type(tags: dict) -> DestinationType | None:
    amenity = tags.get("amenity")
    if amenity in {"hospital", "clinic"}:
        return DestinationType.HOSPITAL
    if amenity == "school":
        return DestinationType.SCHOOL
    if amenity == "pharmacy":
        return DestinationType.PHARMACY
    if tags.get("highway") == "bus_stop":
        return DestinationType.BUS_STOP
    if tags.get("railway") in {"station", "subway_entrance"} or tags.get("public_transport") == "station":
        return DestinationType.METRO_STATION
    if tags.get("office") == "government":
        return DestinationType.GOVERNMENT_OFFICE
    if tags.get("leisure") == "park":
        return DestinationType.PARK
    return None


async def import_osm_network(
    db: AsyncSession,
    *,
    bbox: tuple[float, float, float, float],
    network_type: str = "walk",
    city_code: str | None = None,
) -> dict:
    """Import OSM nodes, edges and essential destinations idempotently.

    bbox is (min_lon, min_lat, max_lon, max_lat), matching OSMnx 2's
    (left, bottom, right, top) convention.
    """
    ox = _require_osmnx()
    import uuid as _uuid

    min_lon, min_lat, max_lon, max_lat = bbox
    center_lat = (min_lat + max_lat) / 2
    center_lon = (min_lon + max_lon) / 2
    from app.schemas.common import GeoPoint

    resolved = await resolve_location(db, GeoPoint(lat=center_lat, lon=center_lon))
    if resolved is None and city_code:
        city = await db.scalar(select(City).where(City.code == city_code))
        if city is not None:
            from app.services.geo import ResolvedLocation

            resolved = ResolvedLocation(
                city_id=city.id,
                city_name=city.name,
                ward_id=None,
                ward_name=None,
                jurisdiction_id=None,
                jurisdiction_name=None,
            )
    if resolved is None:
        raise ValidationError(
            "The bbox center is outside configured city boundaries. Seed a city or pass a supported city code.",
            code="OSM_CITY_UNRESOLVED",
        )
    city_id = resolved.city_id
    graph = ox.graph_from_bbox(
        (min_lon, min_lat, max_lon, max_lat),
        network_type=network_type,
        simplify=True,
        retain_all=False,
    )
    nodes_gdf, edges_gdf = _graph_to_gdfs(ox, graph)
    node_map: dict[int, GraphNode] = {}
    node_coords: dict[int, tuple[float, float]] = {}
    created_nodes = 0
    for osm_id, row in nodes_gdf.iterrows():
        osm_id = int(_first(osm_id))
        lat = float(row["y"])
        lon = float(row["x"])
        node_coords[osm_id] = (lat, lon)
        existing = await db.scalar(
            select(GraphNode).where(GraphNode.city_id == city_id, GraphNode.osm_id == osm_id)
        )
        if existing is not None:
            node_map[osm_id] = existing
            continue
        node = GraphNode(
            city_id=city_id,
            osm_id=osm_id,
            name=None,
            node_type=NodeType.JUNCTION,
            location=f"SRID=4326;POINT({lon} {lat})",
            is_demo=False,
            user_attributes={"source": "OpenStreetMap", "attribution": "© OpenStreetMap contributors"},
        )
        db.add(node)
        await db.flush()
        node_map[osm_id] = node
        created_nodes += 1

    created_edges = 0
    for index, row in edges_gdf.iterrows():
        raw_u = _first(row.get("u"))
        raw_v = _first(row.get("v"))
        if raw_u is None or raw_v is None:
            continue
        u = int(raw_u)
        v = int(raw_v)
        from_node = node_map.get(u)
        to_node = node_map.get(v)
        if from_node is None or to_node is None:
            continue
        osm_way_id = _first(row.get("osmid"))
        try:
            osm_way_id = int(osm_way_id) if osm_way_id is not None else None
        except (TypeError, ValueError):
            osm_way_id = None
        existing = await db.scalar(
            select(GraphEdge).where(
                GraphEdge.city_id == city_id,
                GraphEdge.from_node_id == from_node.id,
                GraphEdge.to_node_id == to_node.id,
                GraphEdge.osm_way_id == osm_way_id if osm_way_id is not None else GraphEdge.osm_way_id.is_(None),
            )
        )
        if existing is not None:
            continue
        highway = str(_first(row.get("highway")) or "")
        footwear = str(_first(row.get("footway")) or "")
        surface = str(_first(row.get("surface")) or "") or None
        tags = {key: row.get(key) for key in row.index if isinstance(key, str)}
        width = _parse_width(row.get("width"))
        wheelchair = str(_first(row.get("wheelchair")) or "").lower()
        ramp = str(_first(row.get("ramp")) or "").lower()
        is_stairs = highway == "steps" or (
            "stairs" in str(_first(row.get("stairs")) or "").lower()
        )
        has_ramp: bool | None = None
        if wheelchair in {"yes", "designated", "limited"}:
            has_ramp = True
        elif wheelchair in {"no"}:
            has_ramp = False
        elif ramp in {"yes"}:
            has_ramp = True
        elif ramp in {"no"}:
            has_ramp = False
        crossing = _first(row.get("crossing")) or _first(row.get("crossing:markings"))
        geometry = _line_wkt(row.get("geometry"))
        length = row.get("length")
        if geometry is None or length is None:
            continue
        edge = GraphEdge(
            city_id=city_id,
            from_node_id=from_node.id,
            to_node_id=to_node.id,
            osm_way_id=osm_way_id,
            name=str(_first(row.get("name")) or "") or None,
            length_m=float(length),
            geometry=geometry,
            surface=surface,
            condition=EdgeCondition.UNKNOWN,
            width_m=width,
            is_stairs=is_stairs or None,
            has_ramp=has_ramp,
            crossing_type=str(crossing) if crossing else None,
            verification_status=EdgeVerification.UNVERIFIED,
            is_temporary=False,
            is_demo=False,
            user_attributes={
                "source": "OpenStreetMap",
                "highway": highway or None,
                "footway": footwear or None,
                "wheelchair_tag": wheelchair or None,
                "imported_at": datetime.now(timezone.utc).isoformat(),
                "attribution": "© OpenStreetMap contributors (ODbL)",
            },
        )
        db.add(edge)
        created_edges += 1
        if created_edges % 200 == 0:
            await db.flush()

    destination_count = 0
    try:
        features = ox.features_from_bbox(
            (min_lon, min_lat, max_lon, max_lat),
            {
                "amenity": ["hospital", "clinic", "school", "pharmacy"],
                "highway": "bus_stop",
                "railway": ["station", "subway_entrance"],
                "public_transport": "station",
                "office": "government",
                "leisure": "park",
            },
        )
    except Exception as exc:  # noqa: BLE001 - POIs are optional
        logger.warning("osm_features_unavailable", extra={"error": str(exc)[:300]})
        features = None
    if features is not None and len(features):
        for osm_index, feature in features.iterrows():
            centroid = feature.geometry.centroid if feature.geometry is not None else None
            if centroid is None:
                continue
            tags = feature.to_dict()
            destination_type = _destination_type(tags)
            if destination_type is None:
                continue
            name = str(tags.get("name") or f"OSM {osm_index[0]}/{osm_index[1]}")[:255]
            exists = await db.scalar(
                select(EssentialDestination).where(
                    EssentialDestination.city_id == city_id,
                    EssentialDestination.name == name,
                )
            )
            if exists is not None:
                continue
            from app.routing.engine import haversine_m

            nearest_id = None
            nearest_distance = None
            for node_osm_id, (node_lat, node_lon) in node_coords.items():
                distance = haversine_m(centroid.y, centroid.x, node_lat, node_lon)
                if nearest_distance is None or distance < nearest_distance:
                    nearest_distance = distance
                    nearest_id = node_osm_id
            matched_node = node_map.get(nearest_id) if nearest_id is not None else None
            db.add(
                EssentialDestination(
                    city_id=city_id,
                    name=name,
                    destination_type=destination_type,
                    location=f"SRID=4326;POINT({centroid.x} {centroid.y})",
                    node_id=matched_node.id
                    if matched_node is not None and nearest_distance is not None and nearest_distance <= 800
                    else None,
                    address=str(tags.get("addr:street") or "") or None,
                    is_demo=False,
                    user_attributes={
                        "source": "OpenStreetMap",
                        "attribution": "© OpenStreetMap contributors",
                    },
                )
            )
            destination_count += 1
    await db.commit()
    logger.info(
        "osm_import_complete",
        extra={
            "nodes": created_nodes,
            "edges": created_edges,
            "destinations": destination_count,
            "city_id": str(city_id),
        },
    )
    return {
        "city_id": str(city_id),
        "created_nodes": created_nodes,
        "created_edges": created_edges,
        "created_destinations": destination_count,
        "note": "OSM data is unverified. Missing attributes remain unknown; attribution required.",
    }
