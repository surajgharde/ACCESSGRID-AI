"""Deterministic mobility-impact and accessibility modelling."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import networkx as nx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from shapely import wkt as shapely_wkt

from app.core.config import get_settings
from app.models.enums import EdgeIssueMatchStatus, IssueStatus, MobilityType
from app.models.geospatial import EssentialDestination, GraphEdge, IssueEdgeLink
from app.models.government import Ward
from app.models.reporting import Issue
from app.routing.engine import (
    ACTIVE_ISSUE_STATUSES,
    RoutingGraph,
    build_profile_graph,
    haversine_m,
    load_essential_nodes,
    load_routing_graph,
)
from app.routing.profiles import policy_for
from app.services.geo import lat_expr, lon_expr

IMPACT_RADIUS_METERS = 1000.0
MAX_ORIGINS = 40


async def _issue_coords(db: AsyncSession, issue: Issue) -> tuple[float, float] | None:
    row = (
        await db.execute(
            select(lat_expr(Issue.location), lon_expr(Issue.location)).where(Issue.id == issue.id)
        )
    ).first()
    if row is None or row[0] is None:
        return None
    return float(row[0]), float(row[1])


def _sample_origins(
    loaded: RoutingGraph, lat: float, lon: float, limit: int
) -> list[str]:
    candidates = [
        (node_id, haversine_m(lat, lon, node.lat, node.lon))
        for node_id, node in loaded.nodes.items()
    ]
    candidates.sort(key=lambda item: (item[1], item[0]))
    within = [node_id for node_id, distance in candidates if distance <= IMPACT_RADIUS_METERS]
    if not within:
        within = [node_id for node_id, _ in candidates[:5]]
    return sorted(within[:limit])


async def compute_issue_mobility_impact(
    db: AsyncSession,
    issue: Issue,
    *,
    profiles: list[MobilityType] | None = None,
) -> dict:
    settings = get_settings()
    coords = await _issue_coords(db, issue)
    if coords is None:
        return {
            "available": False,
            "reason": "Issue has no usable location",
            "profiles": {},
        }
    lat, lon = coords
    loaded_before = await load_routing_graph(db, issue.city_id, exclude_issue_id=issue.id)
    loaded_after = await load_routing_graph(db, issue.city_id)
    destinations = await load_essential_nodes(db, issue.city_id)
    destinations = [
        (destination, node_id)
        for destination, node_id in destinations
        if node_id in loaded_after.graph
    ]
    if not loaded_before.nodes or not destinations:
        return {
            "available": False,
            "reason": "Pedestrian graph or essential destinations are unavailable for this city",
            "profiles": {},
        }
    origins = _sample_origins(loaded_before, lat, lon, settings.routing_sample_origin_limit)
    if not origins:
        return {
            "available": False,
            "reason": "No graph origins near the issue",
            "profiles": {},
        }
    profile_list = profiles or [
        MobilityType.GENERAL,
        MobilityType.WHEELCHAIR,
        MobilityType.ELDERLY,
        MobilityType.STROLLER,
    ]
    link_edges = (
        await db.execute(
            select(GraphEdge)
            .join(IssueEdgeLink, IssueEdgeLink.edge_id == GraphEdge.id)
            .where(
                IssueEdgeLink.issue_id == issue.id,
                IssueEdgeLink.match_status == EdgeIssueMatchStatus.CONFIRMED,
            )
        )
    ).scalars().all()
    affected_edges = [
        {
            "edge_id": str(edge.id),
            "name": edge.name,
            "condition": edge.condition.value,
            "width_m": float(edge.width_m) if edge.width_m is not None else None,
            "is_stairs": edge.is_stairs,
            "has_ramp": edge.has_ramp,
        }
        for edge in link_edges
    ]
    profiles_metrics: dict[str, dict] = {}
    for mobility in profile_list:
        policy = policy_for(mobility)
        before_graph = build_profile_graph(loaded_before, policy)
        after_graph = build_profile_graph(loaded_after, policy)
        destination_metrics: list[dict] = []
        reachable_before = reachable_after = 0
        newly_unreachable: list[str] = []
        detour_pairs = 0
        detour_total = 0.0
        detour_max = 0.0
        affected_od_pairs = 0
        reachable_nodes_before: set[str] = set()
        reachable_nodes_after: set[str] = set()
        for destination, node_id in destinations:
            before_distances = (
                nx.single_source_dijkstra_path_length(
                    before_graph, node_id, weight="route_weight"
                )
                if node_id in before_graph
                else {}
            )
            after_distances = (
                nx.single_source_dijkstra_path_length(
                    after_graph, node_id, weight="route_weight"
                )
                if node_id in after_graph
                else {}
            )
            before_origin_distances = {
                origin: before_distances[origin]
                for origin in origins
                if origin in before_distances
            }
            after_origin_distances = {
                origin: after_distances[origin]
                for origin in origins
                if origin in after_distances
            }
            before_ok = bool(before_origin_distances)
            after_ok = bool(after_origin_distances)
            reachable_before += int(before_ok)
            reachable_after += int(after_ok)
            if before_ok and not after_ok:
                newly_unreachable.append(destination.name)
            reachable_nodes_before.update(
                node for node, distance in before_distances.items() if distance < 1e12
            )
            reachable_nodes_after.update(
                node for node, distance in after_distances.items() if distance < 1e12
            )
            for origin in origins:
                before_distance = before_origin_distances.get(origin)
                after_distance = after_origin_distances.get(origin)
                if before_distance is not None and after_distance is not None:
                    if after_distance - before_distance > 1.0:
                        detour_pairs += 1
                        delta = after_distance - before_distance
                        detour_total += delta
                        detour_max = max(detour_max, delta)
                elif before_distance is not None and after_distance is None:
                    affected_od_pairs += 1
            destination_metrics.append(
                {
                    "destination_id": str(destination.id),
                    "name": destination.name,
                    "type": destination.destination_type.value,
                    "reachable_before": before_ok,
                    "reachable_after": after_ok,
                    "modeled_origin_pairs": len(origins),
                }
            )
        components_before = (
            nx.number_connected_components(nx.Graph(before_graph)) if before_graph.number_of_nodes() else 0
        )
        components_after = (
            nx.number_connected_components(nx.Graph(after_graph)) if after_graph.number_of_nodes() else 0
        )
        profiles_metrics[mobility.value] = {
            "label": policy.label,
            "reachable_destinations_before": reachable_before,
            "reachable_destinations_after": reachable_after,
            "unreachable_destinations": newly_unreachable,
            "destination_details": destination_metrics,
            "modelled_affected_od_pairs": affected_od_pairs,
            "modelled_detour_pairs": detour_pairs,
            "average_detour_m": round(detour_total / detour_pairs, 1) if detour_pairs else 0.0,
            "maximum_detour_m": round(detour_max, 1),
            "graph_components_before": components_before,
            "graph_components_after": components_after,
            "reachable_nodes_before": len(reachable_nodes_before),
            "reachable_nodes_after": len(reachable_nodes_after),
            "newly_disconnected_nodes": max(
                0, len(reachable_nodes_before - reachable_nodes_after)
            ),
        }
    return {
        "available": True,
        "reason": None,
        "profiles": profiles_metrics,
        "observed_facts": {
            "issue_id": str(issue.id),
            "issue_status": issue.status.value,
            "issue_location": {"lat": lat, "lon": lon},
            "linked_edges": affected_edges,
            "essential_destinations_used": len(destinations),
            "sampled_origin_nodes": len(origins),
            "graph_nodes": loaded_after.graph.number_of_nodes(),
            "graph_edges": loaded_after.graph.number_of_edges(),
        },
        "modelled_estimates": {
            "note": "O-D pairs and detours are graph model samples, not population counts.",
            "origin_sampling": f"Nearest {len(origins)} pedestrian graph nodes within "
            f"{int(IMPACT_RADIUS_METERS)} m of the issue; deterministic ordering.",
        },
        "assumptions": [
            "Pedestrian graph geometry is incomplete and may omit real footpaths, crossings or barriers.",
            "OpenStreetMap/imported attributes are not field-verified unless marked VERIFIED.",
            "Modeled journeys are graph node samples, not counts of affected people.",
            "Walking speeds are profile assumptions, not measured travel times.",
            "Infrastructure observations reflect the latest available reports only.",
        ],
    }


async def compute_accessibility_summary(db: AsyncSession, ward_id: uuid.UUID) -> dict:
    ward = await db.get(Ward, ward_id)
    if ward is None:
        return {"available": False, "reason": "Ward not found", "ward_id": ward_id}
    loaded = await load_routing_graph(db, ward.city_id)
    destinations = await load_essential_nodes(db, ward.city_id)
    destinations = [
        (destination, node_id)
        for destination, node_id in destinations
        if node_id in loaded.graph
    ]
    boundary_row = (
        await db.execute(select(func.ST_AsText(Ward.boundary)).where(Ward.id == ward.id))
    ).scalar_one_or_none()
    origins: list[str] = []
    if boundary_row:
        try:
            shape = shapely_wkt.loads(boundary_row)
            origins = sorted(
                node_id
                for node_id, node in loaded.nodes.items()
                if shape.contains(shapely_wkt.loads(f"POINT({node.lon} {node.lat})"))
            )
        except Exception:  # noqa: BLE001 - malformed boundary
            origins = []
    if not origins:
        center_row = (
            await db.execute(
                select(
                    func.ST_Y(func.ST_Centroid(func.ST_GeomFromText(func.ST_AsText(Ward.boundary)))),
                    func.ST_X(func.ST_Centroid(func.ST_GeomFromText(func.ST_AsText(Ward.boundary)))),
                ).where(Ward.id == ward.id)
            )
        ).first()
        if center_row and center_row[0] is not None:
            origins = _sample_origins(
                loaded,
                float(center_row[0]),
                float(center_row[1]),
                get_settings().routing_sample_origin_limit,
            )
    if not loaded.nodes or not destinations or not origins:
        return {
            "available": False,
            "reason": "Insufficient graph, ward boundary or destination data",
            "ward_id": ward.id,
            "ward_name": ward.name,
            "city_id": ward.city_id,
        }
    active_issue_count = int(
        await db.scalar(
            select(func.count(Issue.id)).where(
                Issue.ward_id == ward.id,
                Issue.status.in_(ACTIVE_ISSUE_STATUSES),
            )
        )
        or 0
    )
    profiles: dict[str, dict] = {}
    for mobility in MobilityType:
        policy = policy_for(mobility)
        graph = build_profile_graph(loaded, policy)
        reachable: list[str] = []
        unreachable: list[str] = []
        for destination, node_id in destinations:
            if node_id not in graph:
                unreachable.append(destination.name)
                continue
            distances = nx.single_source_dijkstra_path_length(graph, node_id, weight="route_weight")
            if any(origin in distances for origin in origins):
                reachable.append(destination.name)
            else:
                unreachable.append(destination.name)
        profiles[mobility.value] = {
            "label": policy.label,
            "reachable_destinations": reachable,
            "unreachable_destinations": unreachable,
            "reachable_count": len(reachable),
            "destination_count": len(destinations),
            "origin_nodes": len(origins),
            "coverage_ratio": round(len(reachable) / len(destinations), 3)
            if destinations
            else 0.0,
        }
    return {
        "available": True,
        "reason": None,
        "ward_id": ward.id,
        "ward_name": ward.name,
        "city_id": ward.city_id,
        "profiles": profiles,
        "active_issue_count": active_issue_count,
        "assumptions": [
            "Reachability is computed from sampled graph nodes inside the ward boundary.",
            "A destination is counted reachable if at least one sampled origin connects to it.",
            "Graph completeness and imported attributes limit real-world conclusions.",
        ],
    }
