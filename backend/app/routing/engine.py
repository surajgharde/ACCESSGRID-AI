"""Explainable pedestrian routing over the persisted PostGIS graph."""

from __future__ import annotations

import json
import logging
import math
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

import networkx as nx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.config import get_settings
from app.core.errors import NotFoundError, ValidationError
from app.models.enums import (
    EdgeCondition,
    EdgeIssueMatchStatus,
    EdgeVerification,
    IssueStatus,
    MobilityType,
)
from app.models.geospatial import EssentialDestination, GraphEdge, GraphNode, IssueEdgeLink
from app.models.reporting import Issue
from app.schemas.common import GeoPoint
from app.schemas.routing import (
    AlternativesResponse,
    RouteOut,
    RoutePlanResponse,
    RouteSegment,
)
from app.services.geo import lat_expr, lon_expr
from app.routing.profiles import ProfilePolicy, apply_preferences, policy_for

logger = logging.getLogger(__name__)

ACTIVE_ISSUE_STATUSES = [
    IssueStatus.PUBLISHED,
    IssueStatus.ASSIGNED,
    IssueStatus.ACKNOWLEDGED,
    IssueStatus.IN_PROGRESS,
    IssueStatus.RESOLUTION_SUBMITTED,
    IssueStatus.VERIFICATION_PENDING,
    IssueStatus.REOPENED,
]

R_EARTH_M = 6_371_000.0


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * R_EARTH_M * math.asin(math.sqrt(a))


@dataclass
class RoutingNode:
    id: str
    name: str | None
    lat: float
    lon: float
    node_type: str


@dataclass
class RoutingGraph:
    city_id: uuid.UUID
    graph: nx.MultiDiGraph
    nodes: dict[str, RoutingNode]


@dataclass
class RouteComputation:
    path: list[str]
    graph: nx.MultiDiGraph
    distance_m: float
    weight: float


async def load_routing_graph(
    db: AsyncSession, city_id: uuid.UUID, *, exclude_issue_id: uuid.UUID | None = None
) -> RoutingGraph:
    node_rows = (
        await db.execute(
            select(
                GraphNode,
                lat_expr(GraphNode.location),
                lon_expr(GraphNode.location),
            ).where(GraphNode.city_id == city_id)
        )
    ).all()
    nodes: dict[str, RoutingNode] = {}
    graph = nx.MultiDiGraph()
    for node, lat, lon in node_rows:
        if lat is None or lon is None:
            continue
        key = str(node.id)
        nodes[key] = RoutingNode(
            id=key,
            name=node.name,
            lat=float(lat),
            lon=float(lon),
            node_type=node.node_type.value,
        )
        graph.add_node(key, name=node.name, lat=float(lat), lon=float(lon))
    if not nodes:
        return RoutingGraph(city_id=city_id, graph=graph, nodes=nodes)

    from_node = aliased(GraphNode)
    to_node = aliased(GraphNode)
    edge_rows = (
        await db.execute(
            select(
                GraphEdge,
                lat_expr(from_node.location).label("from_lat"),
                lon_expr(from_node.location).label("from_lon"),
                lat_expr(to_node.location).label("to_lat"),
                lon_expr(to_node.location).label("to_lon"),
                func.ST_AsGeoJSON(GraphEdge.geometry).label("geojson"),
            )
            .join(from_node, from_node.id == GraphEdge.from_node_id)
            .join(to_node, to_node.id == GraphEdge.to_node_id)
            .where(GraphEdge.city_id == city_id)
        )
    ).all()
    edge_ids = [row[0].id for row in edge_rows]
    issues_by_edge: dict[uuid.UUID, list[dict]] = {}
    if edge_ids:
        issue_conditions = [
            IssueEdgeLink.edge_id.in_(edge_ids),
            IssueEdgeLink.match_status == EdgeIssueMatchStatus.CONFIRMED,
            Issue.status.in_(ACTIVE_ISSUE_STATUSES),
        ]
        if exclude_issue_id is not None:
            issue_conditions.append(Issue.id != exclude_issue_id)
        issue_rows = (
            await db.execute(
                select(IssueEdgeLink.edge_id, Issue)
                .join(Issue, Issue.id == IssueEdgeLink.issue_id)
                .where(*issue_conditions)
            )
        ).all()
        for edge_id, issue in issue_rows:
            issues_by_edge.setdefault(edge_id, []).append(
                {
                    "id": str(issue.id),
                    "public_reference": issue.public_reference,
                    "title": issue.title,
                    "subcategory": issue.subcategory,
                    "severity": issue.severity.value,
                    "status": issue.status.value,
                    "duration": (issue.attributes or {}).get("duration"),
                }
            )
    for edge, from_lat, from_lon, to_lat, to_lon, raw_geojson in edge_rows:
        if None in (from_lat, from_lon, to_lat, to_lon):
            continue
        coords = _parse_geojson_coords(raw_geojson) or [
            [float(from_lon), float(from_lat)],
            [float(to_lon), float(to_lat)],
        ]
        data = {
            "id": str(edge.id),
            "from_node": str(edge.from_node_id),
            "to_node": str(edge.to_node_id),
            "name": edge.name,
            "length_m": float(edge.length_m),
            "coords": coords,
            "surface": edge.surface,
            "condition": edge.condition.value,
            "slope_pct": float(edge.slope_pct) if edge.slope_pct is not None else None,
            "width_m": float(edge.width_m) if edge.width_m is not None else None,
            "is_stairs": edge.is_stairs,
            "has_ramp": edge.has_ramp,
            "crossing_type": edge.crossing_type,
            "is_temporary": edge.is_temporary,
            "verification_status": edge.verification_status.value,
            "last_verified_at": edge.last_verified_at.isoformat() if edge.last_verified_at else None,
            "issues": issues_by_edge.get(edge.id, []),
        }
        u, v = str(edge.from_node_id), str(edge.to_node_id)
        if u not in graph or v not in graph:
            continue
        graph.add_edge(u, v, key=str(edge.id), **data)
        reverse = dict(data)
        reverse["coords"] = list(reversed(coords))
        graph.add_edge(v, u, key=str(edge.id), **reverse)
    return RoutingGraph(city_id=city_id, graph=graph, nodes=nodes)


def _parse_geojson_coords(raw) -> list[list[float]] | None:
    if raw is None:
        return None
    try:
        payload = json.loads(raw) if isinstance(raw, str) else raw
        if payload.get("type") == "LineString":
            return [[float(x), float(y)] for x, y in payload["coordinates"]]
    except (ValueError, TypeError, KeyError):
        return None
    return None


def nearest_node(
    loaded: RoutingGraph, point: GeoPoint
) -> tuple[RoutingNode | None, float | None]:
    best: RoutingNode | None = None
    best_distance: float | None = None
    for node in loaded.nodes.values():
        distance = haversine_m(point.lat, point.lon, node.lat, node.lon)
        if best_distance is None or distance < best_distance:
            best = node
            best_distance = distance
    return best, best_distance


def _evidence_age_days(last_verified: str | None) -> int | None:
    if not last_verified:
        return None
    try:
        parsed = datetime.fromisoformat(last_verified)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return max(0, (datetime.now(timezone.utc) - parsed).days)
    except ValueError:
        return None


def evaluate_edge(
    data: dict, policy: ProfilePolicy, preferences: dict | None = None
) -> tuple[str | None, float, list[str]]:
    """Return (hard_block_reason, penalty_multiplier, cost_factors)."""
    preferences = preferences or {}
    reasons: list[str] = []
    multiplier = 1.0
    if data.get("condition") == EdgeCondition.IMPASSABLE.value:
        return "edge is marked impassable", 0.0, ["impassable"]
    if data.get("is_stairs") and policy.hard_stairs:
        return "stair segment is a hard barrier for this mobility profile", 0.0, ["stairs"]
    if data.get("is_stairs"):
        multiplier *= 1.4
        reasons.append("stair segment")
    width = data.get("width_m")
    if width is not None and width < policy.min_width_m:
        return (
            f"known width {width:.1f} m is below the {policy.min_width_m:.1f} m profile minimum",
            0.0,
            ["narrow width"],
        )
    if width is None:
        multiplier *= 1.05
        reasons.append("width unknown")
    slope = data.get("slope_pct")
    if slope is not None and policy.max_slope_pct is not None and abs(slope) > policy.max_slope_pct:
        return (
            f"slope {abs(slope):.1f}% exceeds the {policy.max_slope_pct:.1f}% profile limit",
            0.0,
            ["slope"],
        )
    if data.get("crossing_type") and policy.requires_ramp and data.get("has_ramp") is False:
        return "crossing is known to have no ramp", 0.0, ["missing ramp"]
    if data.get("crossing_type") and policy.requires_ramp and data.get("has_ramp") is None:
        multiplier *= 1.5
        reasons.append("ramp availability unknown")

    condition = data.get("condition")
    if condition == EdgeCondition.POOR.value:
        multiplier *= policy.poor_condition_penalty
        reasons.append("poor surface condition")
    elif condition == EdgeCondition.FAIR.value:
        multiplier *= policy.fair_condition_penalty
        reasons.append("fair surface condition")
    elif condition == EdgeCondition.UNKNOWN.value:
        multiplier *= policy.unknown_condition_penalty
        reasons.append("condition unknown")
    verification = data.get("verification_status")
    if verification == EdgeVerification.UNVERIFIED.value:
        if preferences.get("avoid_unverified"):
            return "edge condition is unverified and preferences require verified evidence", 0.0, ["unverified"]
        multiplier *= policy.unverified_penalty
        reasons.append("condition unverified")
    elif verification == EdgeVerification.DISPUTED.value:
        multiplier *= 1.3
        reasons.append("condition disputed")
    age = _evidence_age_days(data.get("last_verified_at"))
    if age is not None and age > policy.max_evidence_age_days:
        multiplier *= 1.10
        reasons.append(f"evidence older than {policy.max_evidence_age_days} days")
    surface = (data.get("surface") or "").lower()
    if surface in {"gravel", "unpaved", "cobblestone", "sett", "dirt", "ground"}:
        multiplier *= 1.30 if policy.requires_ramp else 1.10
        reasons.append("rough surface")

    for issue in data.get("issues", []):
        subcategory = issue.get("subcategory")
        severity = issue.get("severity")
        if subcategory in {"blocked_crossing", "road_obstruction"}:
            return f"active {subcategory.replace('_', ' ')} blocks this segment", 0.0, [subcategory]
        if subcategory == "missing_ramp" and policy.requires_ramp:
            return "active missing-ramp defect blocks this segment for this profile", 0.0, ["missing_ramp"]
        if (
            subcategory in {"broken_footpath", "missing_footpath"}
            and policy.requires_ramp
            and severity in {"HIGH", "CRITICAL"}
        ):
            return f"active {subcategory.replace('_', ' ')} is a hard barrier for this profile", 0.0, [subcategory]
        penalty = policy.issue_penalties.get(subcategory or "", 1.0)
        if penalty > 1.0:
            multiplier *= penalty
            reasons.append(f"active issue: {(subcategory or 'unknown').replace('_', ' ')}")
    return None, multiplier, reasons


def build_profile_graph(
    loaded: RoutingGraph,
    policy: ProfilePolicy,
    preferences: dict | None = None,
    *,
    extra_issue_edges: set[str] | None = None,
) -> nx.MultiDiGraph:
    graph = loaded.graph.copy()
    to_remove: list[tuple[str, str, str]] = []
    for u, v, key, data in graph.edges(keys=True, data=True):
        block_reason, multiplier, reasons = evaluate_edge(data, policy, preferences)
        if block_reason:
            to_remove.append((u, v, key))
            continue
        graph[u][v][key]["route_weight"] = max(0.01, float(data["length_m"]) * multiplier)
        graph[u][v][key]["cost_factors"] = reasons
    for u, v, key in to_remove:
        if graph.has_edge(u, v, key):
            graph.remove_edge(u, v, key)
    if extra_issue_edges:
        for u, v, key, data in list(graph.edges(keys=True, data=True)):
            if str(data.get("id")) in extra_issue_edges:
                graph.remove_edge(u, v, key)
    graph.remove_nodes_from(list(nx.isolates(graph)))
    return graph


def _build_baseline_graph(loaded: RoutingGraph) -> nx.MultiDiGraph:
    graph = loaded.graph.copy()
    for _u, _v, _key, data in graph.edges(keys=True, data=True):
        data["route_weight"] = float(data["length_m"])
    return graph


def _shortest_path(
    graph: nx.MultiDiGraph, source: str, target: str, weight: str = "route_weight"
) -> list[str] | None:
    try:
        return nx.shortest_path(graph, source=source, target=target, weight=weight)
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        return None


def _select_edge(graph: nx.MultiDiGraph, u: str, v: str) -> tuple[str, dict] | None:
    if not graph.has_edge(u, v):
        return None
    edges = graph[u][v]
    key, data = min(
        edges.items(), key=lambda item: float(item[1].get("route_weight", 1e18))
    )
    return str(key), data


def _compute_route(
    loaded: RoutingGraph,
    graph: nx.MultiDiGraph,
    path: list[str],
    policy: ProfilePolicy,
    *,
    kind: str,
    baseline_edges: set[str] | None = None,
) -> RouteOut:
    total_distance = 0.0
    total_weight = 0.0
    segments: list[RouteSegment] = []
    geometry: list[list[float]] = []
    obstacles: list[dict] = []
    unknown: list[dict] = []
    avoided: list[str] = []
    seen_issues: set[str] = set()
    for u, v in zip(path, path[1:]):
        selected = _select_edge(graph, u, v)
        if selected is None:
            continue
        edge_id, data = selected
        length = float(data["length_m"])
        total_distance += length
        total_weight += float(data.get("route_weight", length))
        coords = data.get("coords") or []
        for lon, lat in coords:
            if not geometry or geometry[-1] != [lon, lat]:
                geometry.append([lon, lat])
        if data.get("condition") == EdgeCondition.UNKNOWN.value or data.get(
            "verification_status"
        ) == EdgeVerification.UNVERIFIED.value:
            unknown.append(
                {
                    "edge_id": edge_id,
                    "name": data.get("name"),
                    "condition": data.get("condition"),
                    "verification_status": data.get("verification_status"),
                }
            )
        issue_refs = []
        for issue in data.get("issues", []):
            issue_refs.append(issue)
            if issue["id"] in seen_issues:
                continue
            seen_issues.add(issue["id"])
            obstacles.append(
                {
                    "issue_id": issue["id"],
                    "public_reference": issue.get("public_reference"),
                    "title": issue.get("title"),
                    "subcategory": issue.get("subcategory"),
                    "severity": issue.get("severity"),
                    "status": issue.get("status"),
                    "edge_id": edge_id,
                }
            )
        segments.append(
            RouteSegment(
                edge_id=edge_id,
                name=data.get("name"),
                distance_m=round(length, 1),
                condition=data.get("condition") or "UNKNOWN",
                surface=data.get("surface"),
                width_m=data.get("width_m"),
                is_stairs=data.get("is_stairs"),
                has_ramp=data.get("has_ramp"),
                verification_status=data.get("verification_status") or "UNVERIFIED",
                evidence_age_days=_evidence_age_days(data.get("last_verified_at")),
                issues=issue_refs,
                cost_factors=data.get("cost_factors") or [],
            )
        )
        if baseline_edges is not None and edge_id not in baseline_edges:
            for reason in data.get("cost_factors") or []:
                if "unknown" in reason or "stairs" in reason or "poor" in reason:
                    avoided.append(f"{reason} on {data.get('name') or edge_id}")
    duration = (total_distance / policy.walking_speed_mps) / 60.0 if total_distance else None
    explanation: list[str] = []
    if kind == "BASELINE":
        explanation.append(
            "Shortest distance path. It ignores profile barriers and may include segments "
            "that are not traversable by this mobility profile."
        )
    else:
        explanation.append(
            f"Profile-aware route for {policy.label}; cost includes distance, surface condition, "
            "verification uncertainty and active infrastructure issues."
        )
        if obstacles:
            explanation.append(
                f"Route passes {len(obstacles)} active issue observation(s); see known_obstacles."
            )
        if unknown:
            explanation.append(
                f"{len(unknown)} segment(s) have unknown or unverified conditions."
            )
        if avoided:
            unique_avoided = list(dict.fromkeys(avoided))[:5]
            explanation.append(
                "This route avoids conditions present on the distance baseline: "
                + "; ".join(unique_avoided)
            )
        else:
            explanation.append("No baseline barrier was avoided on this graph snapshot.")
    return RouteOut(
        available=True,
        kind=kind,
        profile=policy.key,
        distance_m=round(total_distance, 1),
        duration_minutes=round(duration, 1) if duration is not None else None,
        geometry=geometry,
        segments=segments,
        known_obstacles=obstacles,
        avoided_barriers=list(dict.fromkeys(avoided))[:10],
        unknown_condition_segments=unknown,
        explanation=explanation,
        accessibility_aware=kind != "BASELINE",
    )


async def plan_routes(
    db: AsyncSession,
    *,
    origin: GeoPoint,
    destination: GeoPoint,
    profile: MobilityType,
    preferences: dict | None,
    city_id: uuid.UUID | None,
    include_alternatives: bool = True,
) -> RoutePlanResponse:
    settings = get_settings()
    try:
        base_policy = policy_for(profile)
    except ValueError as exc:
        raise ValidationError(str(exc), code="UNKNOWN_MOBILITY_PROFILE") from exc
    policy = apply_preferences(base_policy, preferences)
    if city_id is None:
        from app.services.geo import resolve_location

        resolved = await resolve_location(db, origin)
        if resolved is None:
            raise ValidationError(
                "Origin is outside configured city boundaries", code="LOCATION_UNVERIFIED"
            )
        city_id = resolved.city_id
    loaded = await load_routing_graph(db, city_id)
    if not loaded.nodes:
        raise ValidationError(
            "No pedestrian graph is available for this city",
            code="NO_GRAPH_DATA",
            details={"city_id": str(city_id)},
        )
    start, start_distance = nearest_node(loaded, origin)
    end, end_distance = nearest_node(loaded, destination)
    if start is None or end is None:
        raise ValidationError("Could not snap route endpoints", code="NO_NEARBY_GRAPH_NODE")
    max_snap = settings.routing_max_snap_meters
    if start_distance is not None and start_distance > max_snap:
        raise ValidationError(
            "Origin is too far from the pedestrian network",
            code="NO_NEARBY_GRAPH_NODE",
            details={"snap_distance_m": round(start_distance, 1), "limit_m": max_snap},
        )
    if end_distance is not None and end_distance > max_snap:
        raise ValidationError(
            "Destination is too far from the pedestrian network",
            code="NO_NEARBY_GRAPH_NODE",
            details={"snap_distance_m": round(end_distance, 1), "limit_m": max_snap},
        )

    weighted = build_profile_graph(loaded, policy, preferences)
    baseline_graph = _build_baseline_graph(loaded)
    baseline_path = _shortest_path(baseline_graph, start.id, end.id)
    recommended_path = _shortest_path(weighted, start.id, end.id)

    baseline_route = (
        _compute_route(loaded, baseline_graph, baseline_path, policy, kind="BASELINE")
        if baseline_path
        else None
    )
    recommended_route = None
    alternative_route = None
    no_route_reason = None
    if recommended_path:
        baseline_edges = {
            key
            for u, v in zip(baseline_path, baseline_path[1:])
            for key in (baseline_graph.get_edge_data(u, v) or {}).keys()
        }
        recommended_route = _compute_route(
            loaded,
            weighted,
            recommended_path,
            policy,
            kind="RECOMMENDED",
            baseline_edges=baseline_edges,
        )
        if include_alternatives:
            alternative_route = _find_alternative(
                loaded, weighted, recommended_path, policy
            )
    else:
        if baseline_path:
            no_route_reason = (
                "No pedestrian route compatible with this mobility profile was found. "
                "The distance baseline exists but contains known hard barriers."
            )
        else:
            no_route_reason = "No pedestrian route exists between the snapped endpoints in the graph."
    return RoutePlanResponse(
        profile=profile,
        recommended=recommended_route,
        baseline=baseline_route,
        alternative=alternative_route,
        no_route_reason=no_route_reason,
        origin_snap_distance_m=round(start_distance, 1) if start_distance is not None else None,
        destination_snap_distance_m=round(end_distance, 1)
        if end_distance is not None
        else None,
    )


def _find_alternative(
    loaded: RoutingGraph,
    weighted: nx.MultiDiGraph,
    recommended_path: list[str],
    policy: ProfilePolicy,
) -> RouteOut | None:
    for factor in (4.0, 25.0, 1000.0):
        penalised = weighted.copy()
        for u, v in zip(recommended_path, recommended_path[1:]):
            if not penalised.has_edge(u, v):
                continue
            for key in penalised[u][v]:
                data = penalised[u][v][key]
                data["route_weight"] = float(data.get("route_weight", data["length_m"])) * factor
        path = _shortest_path(penalised, recommended_path[0], recommended_path[-1])
        if path and path != recommended_path:
            return _compute_route(loaded, penalised, path, policy, kind="ALTERNATIVE")
    return None


async def plan_alternatives(
    db: AsyncSession,
    *,
    origin: GeoPoint,
    destination: GeoPoint,
    profile: MobilityType,
    preferences: dict | None,
    city_id: uuid.UUID | None,
) -> AlternativesResponse:
    main = await plan_routes(
        db,
        origin=origin,
        destination=destination,
        profile=profile,
        preferences=preferences,
        city_id=city_id,
        include_alternatives=True,
    )
    routes: list[RouteOut] = []
    if main.recommended:
        routes.append(main.recommended)
    if main.alternative:
        routes.append(main.alternative)
    return AlternativesResponse(
        profile=main.profile, routes=routes, no_route_reason=main.no_route_reason
    )


async def load_essential_nodes(
    db: AsyncSession, city_id: uuid.UUID
) -> list[tuple[EssentialDestination, str]]:
    rows = (
        await db.execute(
            select(EssentialDestination).where(EssentialDestination.city_id == city_id)
        )
    ).scalars().all()
    result: list[tuple[EssentialDestination, str]] = []
    for destination in rows:
        if destination.node_id:
            result.append((destination, str(destination.node_id)))
    return result
