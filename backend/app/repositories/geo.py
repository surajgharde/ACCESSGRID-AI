"""Persistence helpers for matching civic issues to pedestrian graph edges."""

from __future__ import annotations

import logging
import uuid

from geoalchemy2.functions import ST_GeogFromText
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import EdgeIssueMatchStatus, IssueCategory, IssueStatus
from app.models.geospatial import GraphEdge, IssueEdgeLink
from app.models.reporting import Issue
from app.services.geo import lat_expr, lon_expr

logger = logging.getLogger(__name__)

PEDESTRIAN_AFFECTING_SUBCATEGORIES = {
    "pothole",
    "damaged_road",
    "road_obstruction",
    "broken_footpath",
    "missing_footpath",
    "missing_ramp",
    "blocked_crossing",
    "damaged_tactile_paving",
    "waterlogging",
    "blocked_drain",
}

SEARCH_RADIUS_METERS = 30.0
CONFIDENT_MATCH_METERS = 12.0
AMBIGUITY_MARGIN_METERS = 6.0


async def ensure_issue_edge_links(
    db: AsyncSession, issue: Issue, *, actor_id: uuid.UUID | None = None
) -> list[IssueEdgeLink]:
    if issue.subcategory not in PEDESTRIAN_AFFECTING_SUBCATEGORIES or issue.location is None:
        return []
    row = (
        await db.execute(
            select(lat_expr(Issue.location), lon_expr(Issue.location)).where(Issue.id == issue.id)
        )
    ).first()
    if row is None or row[0] is None:
        return []
    point = ST_GeogFromText(f"SRID=4326;POINT({row[1]} {row[0]})")
    distance = func.ST_Distance(GraphEdge.geometry, point)
    candidates = (
        await db.execute(
            select(GraphEdge, distance.label("distance"))
            .where(
                GraphEdge.city_id == issue.city_id,
                GraphEdge.geometry.is_not(None),
                func.ST_DWithin(GraphEdge.geometry, point, SEARCH_RADIUS_METERS),
            )
            .order_by(distance)
            .limit(5)
        )
    ).all()
    if not candidates:
        return []
    nearest_edge, nearest_distance = candidates[0]
    nearest_distance = float(nearest_distance or SEARCH_RADIUS_METERS)
    ambiguous = (
        len(candidates) > 1
        and float(candidates[1][1] or SEARCH_RADIUS_METERS) - nearest_distance
        < AMBIGUITY_MARGIN_METERS
    )
    confirmed = nearest_distance <= CONFIDENT_MATCH_METERS and not ambiguous
    edges_to_link = candidates[:2] if ambiguous else candidates[:1]
    links: list[IssueEdgeLink] = []
    for edge, candidate_distance in edges_to_link:
        existing = await db.scalar(
            select(IssueEdgeLink).where(
                IssueEdgeLink.issue_id == issue.id, IssueEdgeLink.edge_id == edge.id
            )
        )
        if existing is not None:
            links.append(existing)
            continue
        confidence = max(0.2, min(1.0, 1.0 - float(candidate_distance) / SEARCH_RADIUS_METERS))
        link = IssueEdgeLink(
            issue_id=issue.id,
            edge_id=edge.id,
            match_status=EdgeIssueMatchStatus.CONFIRMED
            if confirmed and edge.id == nearest_edge.id
            else EdgeIssueMatchStatus.PENDING,
            confidence=round(confidence, 3),
            distance_m=round(float(candidate_distance), 2),
            linked_by=actor_id,
            notes=(
                "Single nearest pedestrian edge; automatic high-confidence match"
                if confirmed
                else "Ambiguous spatial match; explicit confirmation required"
            ),
        )
        db.add(link)
        links.append(link)
    await db.flush()
    return links


async def edges_for_issue(db: AsyncSession, issue_id: uuid.UUID) -> list[IssueEdgeLink]:
    return list(
        (
            await db.execute(
                select(IssueEdgeLink).where(
                    IssueEdgeLink.issue_id == issue_id,
                    IssueEdgeLink.match_status != EdgeIssueMatchStatus.REJECTED,
                )
            )
        ).scalars().all()
    )
