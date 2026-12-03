"""GeoJSON feature collections for the public MapLibre map."""

from __future__ import annotations

import json
import math
import uuid
from datetime import datetime, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import (
    EdgeIssueMatchStatus,
    IssueStatus,
    PublicMediaStatus,
)
from app.models.geospatial import EssentialDestination, GraphEdge, IssueEdgeLink
from app.models.reporting import Issue, IssueReportLink, ReportMedia
from app.schemas.map import GeoFeature, GeoFeatureCollection
from app.services.geo import bbox_polygon, lat_expr, lon_expr
from app.services.issues import PUBLIC_EXPOSED_STATUSES
from app.services.storage import get_storage

DEFAULT_MAP_LIMIT = 500
INFRA_LIMIT = 400


def _freshness(last_verified: datetime | None) -> str:
    if last_verified is None:
        return "UNKNOWN"
    days = (datetime.now(timezone.utc) - last_verified).days
    if days <= 30:
        return "FRESH"
    if days <= 180:
        return "AGING"
    return "STALE"


async def issue_features(
    db: AsyncSession,
    *,
    bbox=None,
    category: str | None = None,
    severity: str | None = None,
    status: str | None = None,
    ward_id: uuid.UUID | None = None,
    city_id: uuid.UUID | None = None,
    search: str | None = None,
    include_resolved: bool = True,
    limit: int = DEFAULT_MAP_LIMIT,
    cluster: bool = False,
    zoom: int = 13,
    include_media: bool = True,
    include_demo: bool = True,
) -> GeoFeatureCollection:
    conditions = [Issue.is_public.is_(True), Issue.status.in_(PUBLIC_EXPOSED_STATUSES)]
    if not include_demo:
        conditions.append(Issue.is_demo.is_(False))
    if not include_resolved:
        conditions.append(Issue.status.notin_([IssueStatus.RESOLVED]))
    if category:
        conditions.append(Issue.category == category)
    if severity:
        conditions.append(Issue.severity == severity)
    if status:
        conditions.append(Issue.status == status)
    if ward_id:
        conditions.append(Issue.ward_id == ward_id)
    if city_id:
        conditions.append(Issue.city_id == city_id)
    if search:
        pattern = f"%{search.strip()}%"
        conditions.append(
            or_(Issue.title.ilike(pattern), Issue.public_reference.ilike(pattern))
        )
    if bbox is not None:
        conditions.append(
            func.ST_Intersects(
                Issue.location,
                func.ST_GeogFromText(bbox_polygon(bbox)),
            )
        )
    rows = (
        await db.execute(
            select(
                Issue,
                lat_expr(Issue.location).label("lat"),
                lon_expr(Issue.location).label("lon"),
            )
            .where(*conditions)
            .order_by(Issue.first_reported_at.desc())
            .limit(limit + 1)
        )
    ).all()
    truncated = len(rows) > limit
    rows = rows[:limit]
    issue_ids = [row[0].id for row in rows]
    media_by_issue: dict[uuid.UUID, list[dict]] = {}
    if include_media and issue_ids:
        media_rows = (
            await db.execute(
                select(IssueReportLink.issue_id, ReportMedia)
                .join(ReportMedia, ReportMedia.report_id == IssueReportLink.report_id)
                .where(
                    IssueReportLink.issue_id.in_(issue_ids),
                    ReportMedia.public_status == PublicMediaStatus.APPROVED,
                )
            )
        ).all()
        storage = get_storage()
        for issue_id, media in media_rows:
            if len(media_by_issue.get(issue_id, [])) >= 2:
                continue
            url = None
            if media.public_key:
                try:
                    url = await storage.presigned_get_url(media.public_key, public=True)
                except Exception:  # pragma: no cover
                    url = None
            media_by_issue.setdefault(issue_id, []).append(
                {
                    "id": str(media.id),
                    "media_type": media.media_type.value,
                    "mime_type": media.mime_type,
                    "url": url,
                }
            )

    features: list[GeoFeature] = []
    if cluster and rows:
        cell = max(0.0008, 360.0 / (2 ** (int(zoom) + 3)))
        buckets: dict[tuple[int, int], list] = {}
        for issue, lat, lon in rows:
            bucket = (math.floor(float(lon) / cell), math.floor(float(lat) / cell))
            buckets.setdefault(bucket, []).append((issue, lat, lon))
        for bucket, entries in sorted(buckets.items()):
            lats = [float(e[1]) for e in entries]
            lons = [float(e[2]) for e in entries]
            features.append(
                GeoFeature(
                    geometry={
                        "type": "Point",
                        "coordinates": [sum(lons) / len(lons), sum(lats) / len(lats)],
                    },
                    properties={
                        "cluster": True,
                        "count": len(entries),
                        "issue_ids": [str(e[0].id) for e in entries[:50]],
                        "categories": sorted({e[0].category.value for e in entries}),
                        "is_demo": all(e[0].is_demo for e in entries),
                        "demo_count": sum(e[0].is_demo for e in entries),
                        "max_severity": _max_severity([e[0].severity.value for e in entries]),
                    },
                )
            )
    else:
        for issue, lat, lon in rows:
            if lat is None or lon is None:
                continue
            features.append(
                GeoFeature(
                    geometry={"type": "Point", "coordinates": [float(lon), float(lat)]},
                    properties={
                        "cluster": False,
                        "id": str(issue.id),
                        "public_reference": issue.public_reference,
                        "title": issue.title,
                        "category": issue.category.value,
                        "subcategory": issue.subcategory,
                        "severity": issue.severity.value,
                        "status": issue.status.value,
                        "confirmation_count": issue.confirmation_count,
                        "last_verified_at": issue.last_verified_at.isoformat()
                        if issue.last_verified_at
                        else None,
                        "evidence_freshness": _freshness(issue.last_verified_at),
                        "first_reported_at": issue.first_reported_at.isoformat(),
                        "address_text": issue.address_text,
                        "public_media": media_by_issue.get(issue.id, []),
                        "is_demo": issue.is_demo,
                    },
                )
            )
    return GeoFeatureCollection(
        features=features, count=len(features), truncated=truncated, clustered=cluster
    )


def _max_severity(values: list[str]) -> str:
    rank = {"UNKNOWN": 0, "LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}
    return max(values, key=lambda value: rank.get(value, 0)) if values else "UNKNOWN"


async def destination_features(
    db: AsyncSession,
    *,
    bbox=None,
    destination_type: str | None = None,
    city_id: uuid.UUID | None = None,
) -> GeoFeatureCollection:
    conditions = []
    if city_id:
        conditions.append(EssentialDestination.city_id == city_id)
    if destination_type:
        conditions.append(EssentialDestination.destination_type == destination_type)
    if bbox is not None:
        conditions.append(
            func.ST_Intersects(
                EssentialDestination.location,
                func.ST_GeogFromText(bbox_polygon(bbox)),
            )
        )
    rows = (
        await db.execute(
            select(
                EssentialDestination,
                lat_expr(EssentialDestination.location),
                lon_expr(EssentialDestination.location),
            )
            .where(*conditions)
            .order_by(EssentialDestination.name)
            .limit(1000)
        )
    ).all()
    features = []
    for destination, lat, lon in rows:
        if lat is None or lon is None:
            continue
        features.append(
            GeoFeature(
                geometry={"type": "Point", "coordinates": [float(lon), float(lat)]},
                properties={
                    "id": str(destination.id),
                    "name": destination.name,
                    "type": destination.destination_type.value,
                    "address": destination.address,
                    "node_id": str(destination.node_id) if destination.node_id else None,
                    "is_demo": destination.is_demo,
                },
            )
        )
    return GeoFeatureCollection(features=features, count=len(features))


async def infrastructure_features(
    db: AsyncSession,
    *,
    bbox=None,
    city_id: uuid.UUID | None = None,
    condition: str | None = None,
    include_unknown: bool = True,
) -> GeoFeatureCollection:
    conditions = []
    if city_id:
        conditions.append(GraphEdge.city_id == city_id)
    if condition:
        conditions.append(GraphEdge.condition == condition)
    if bbox is not None:
        conditions.append(
            func.ST_Intersects(GraphEdge.geometry, func.ST_GeogFromText(bbox_polygon(bbox)))
        )
    rows = (
        await db.execute(
            select(GraphEdge, func.ST_AsGeoJSON(GraphEdge.geometry).label("geojson"))
            .where(*conditions)
            .limit(INFRA_LIMIT)
        )
    ).all()
    edge_ids = [row[0].id for row in rows]
    issue_counts: dict[uuid.UUID, int] = {}
    if edge_ids:
        count_rows = (
            await db.execute(
                select(IssueEdgeLink.edge_id, func.count(IssueEdgeLink.issue_id))
                .where(
                    IssueEdgeLink.edge_id.in_(edge_ids),
                    IssueEdgeLink.match_status == EdgeIssueMatchStatus.CONFIRMED,
                )
                .group_by(IssueEdgeLink.edge_id)
            )
        ).all()
        issue_counts = {edge_id: int(count) for edge_id, count in count_rows}
    features = []
    for edge, raw_geojson in rows:
        if raw_geojson is None:
            continue
        try:
            geometry = json.loads(raw_geojson) if isinstance(raw_geojson, str) else raw_geojson
        except ValueError:
            continue
        features.append(
            GeoFeature(
                geometry=geometry,
                properties={
                    "id": str(edge.id),
                    "name": edge.name,
                    "condition": edge.condition.value,
                    "surface": edge.surface,
                    "width_m": float(edge.width_m) if edge.width_m is not None else None,
                    "is_stairs": edge.is_stairs,
                    "has_ramp": edge.has_ramp,
                    "crossing_type": edge.crossing_type,
                    "verification_status": edge.verification_status.value,
                    "last_verified_at": edge.last_verified_at.isoformat()
                    if edge.last_verified_at
                    else None,
                    "evidence_freshness": _freshness(edge.last_verified_at),
                    "active_issue_count": issue_counts.get(edge.id, 0),
                    "is_temporary": edge.is_temporary,
                    "is_demo": edge.is_demo,
                },
            )
        )
    return GeoFeatureCollection(features=features, count=len(features))
