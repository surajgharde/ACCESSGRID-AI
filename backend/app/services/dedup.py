"""Hybrid duplicate detection: proximity, taxonomy, embeddings and media hashes."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from geoalchemy2.functions import ST_GeogFromText
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import GeminiGateway, cosine_similarity
from app.core.config import get_settings
from app.models.enums import IssueStatus
from app.models.reporting import Issue, IssueReportLink, Report, ReportMedia
from app.services.geo import lat_expr, lon_expr
from app.services.storage import hamming_distance_hex

logger = logging.getLogger(__name__)

RADIUS_METERS = 120.0
CANDIDATE_LIMIT = 20

CANDIDATE_STATUSES = [
    IssueStatus.PUBLISHED,
    IssueStatus.ASSIGNED,
    IssueStatus.ACKNOWLEDGED,
    IssueStatus.IN_PROGRESS,
    IssueStatus.RESOLUTION_SUBMITTED,
    IssueStatus.VERIFICATION_PENDING,
    IssueStatus.RESOLVED,
    IssueStatus.REOPENED,
]

CATEGORY_GROUPS = {
    "pothole": "road_surface",
    "damaged_road": "road_surface",
    "road_obstruction": "road_obstruction",
    "broken_footpath": "pedestrian_path",
    "missing_footpath": "pedestrian_path",
    "missing_ramp": "pedestrian_path",
    "blocked_crossing": "pedestrian_path",
    "damaged_tactile_paving": "pedestrian_path",
    "garbage_accumulation": "sanitation",
    "overflowing_bin": "sanitation",
    "waterlogging": "drainage",
    "blocked_drain": "drainage",
    "water_leakage": "drainage",
    "broken_streetlight": "lighting",
    "damaged_bus_stop": "public_asset",
    "damaged_public_property": "public_asset",
}


@dataclass
class DuplicateCandidate:
    issue: Issue
    distance_m: float | None
    similarity_score: float
    reasons: list[str]
    location_lat: float | None
    location_lon: float | None

    def to_dict(self) -> dict:
        return {
            "issue_id": str(self.issue.id),
            "public_reference": self.issue.public_reference,
            "title": self.issue.title,
            "category": self.issue.category.value,
            "subcategory": self.issue.subcategory,
            "status": self.issue.status.value,
            "severity": self.issue.severity.value,
            "distance_m": round(self.distance_m, 1) if self.distance_m is not None else None,
            "similarity_score": round(self.similarity_score, 3),
            "reasons": self.reasons,
            "location": (
                {"lat": self.location_lat, "lon": self.location_lon}
                if self.location_lat is not None
                else None
            ),
            "last_verified_at": self.issue.last_verified_at.isoformat()
            if self.issue.last_verified_at
            else None,
        }


async def _report_location(db: AsyncSession, report: Report) -> tuple[float, float] | None:
    row = (
        await db.execute(
            select(lat_expr(Report.location), lon_expr(Report.location)).where(
                Report.id == report.id
            )
        )
    ).first()
    if row is None or row[0] is None:
        return None
    return float(row[0]), float(row[1])


async def _report_embedding(db: AsyncSession, report: Report) -> list[float] | None:
    if report.embedding is not None:
        return [float(v) for v in report.embedding]
    if not report.description:
        return None
    try:
        result = await GeminiGateway(get_settings()).embed_texts(
            [report.description], task_type="RETRIEVAL_DOCUMENT"
        )
        return result.vectors[0] if result.vectors else None
    except Exception as exc:  # noqa: BLE001 - degraded duplicate detection is explicit
        logger.info("duplicate_embedding_unavailable", extra={"error": str(exc)})
        return None


async def find_duplicate_candidates(
    db: AsyncSession,
    report: Report,
    *,
    radius_meters: float = RADIUS_METERS,
    limit: int = CANDIDATE_LIMIT,
) -> list[DuplicateCandidate]:
    coords = await _report_location(db, report)
    if coords is None:
        return []
    lat, lon = coords
    point = ST_GeogFromText(f"SRID=4326;POINT({lon} {lat})")
    distance_expr = func.ST_Distance(Issue.location, point)
    stmt = (
        select(
            Issue,
            distance_expr.label("distance"),
            lat_expr(Issue.location).label("lat"),
            lon_expr(Issue.location).label("lon"),
        )
        .where(
            Issue.city_id == report.city_id if report.city_id else True,
            Issue.status.in_(CANDIDATE_STATUSES),
            func.ST_DWithin(Issue.location, point, radius_meters),
        )
        .order_by(distance_expr)
        .limit(limit)
    )
    rows = (await db.execute(stmt)).all()
    if not rows:
        return []
    embedding = await _report_embedding(db, report)

    # Media perceptual hash comparison for the candidate issue set.
    issue_ids = [row[0].id for row in rows]
    hash_rows = (
        await db.execute(
            select(IssueReportLink.issue_id, ReportMedia.perceptual_hash)
            .join(ReportMedia, ReportMedia.report_id == IssueReportLink.report_id)
            .where(
                IssueReportLink.issue_id.in_(issue_ids),
                ReportMedia.perceptual_hash.is_not(None),
            )
        )
    ).all()
    hashes_by_issue: dict[uuid.UUID, list[str]] = {}
    for issue_id, phash in hash_rows:
        hashes_by_issue.setdefault(issue_id, []).append(phash)
    report_hash = None
    if report.id:
        report_hash = await db.scalar(
            select(ReportMedia.perceptual_hash).where(
                ReportMedia.report_id == report.id,
                ReportMedia.perceptual_hash.is_not(None),
            )
        )

    candidates: list[DuplicateCandidate] = []
    for issue, distance, lat_value, lon_value in rows:
        distance_m = float(distance) if distance is not None else None
        reasons: list[str] = []
        proximity_score = max(0.0, 1.0 - (distance_m or 0) / radius_meters)
        if distance_m is not None:
            reasons.append(f"within {round(distance_m)} m")
        category_score = 0.0
        if report.attributes.get("proposed_category") == issue.category.value:
            category_score = 1.0
        elif report.attributes.get("proposed_subcategory") and report.attributes.get(
            "proposed_subcategory"
        ) == issue.subcategory:
            category_score = 1.0
        else:
            group = CATEGORY_GROUPS.get(report.attributes.get("proposed_subcategory") or "", None)
            issue_group = CATEGORY_GROUPS.get(issue.subcategory or "", None)
            if group and issue_group and group == issue_group:
                category_score = 0.65
            elif issue.category.value == report.attributes.get("proposed_category"):
                category_score = 0.8
        if category_score >= 0.6:
            reasons.append("similar infrastructure category")
        embedding_score = 0.0
        if embedding is not None and issue.embedding is not None:
            embedding_score = max(
                0.0, cosine_similarity(embedding, [float(v) for v in issue.embedding])
            )
            if embedding_score >= 0.65:
                reasons.append("similar description semantics")
        hash_score = 0.0
        if report_hash:
            for candidate_hash in hashes_by_issue.get(issue.id, []):
                try:
                    if hamming_distance_hex(report_hash, candidate_hash) <= 10:
                        hash_score = 1.0
                        reasons.append("visually similar media (perceptual hash)")
                        break
                except (ValueError, TypeError):
                    continue
        age_days = max(
            0,
            (datetime.now(timezone.utc) - issue.first_reported_at).days,
        ) if issue.first_reported_at else 365
        recency_score = max(0.0, 1.0 - age_days / 365.0)
        if recency_score >= 0.6:
            reasons.append("recent observation")
        score = (
            0.30 * proximity_score
            + 0.25 * category_score
            + 0.25 * embedding_score
            + 0.10 * hash_score
            + 0.10 * recency_score
        )
        if score < 0.35:
            continue
        candidates.append(
            DuplicateCandidate(
                issue=issue,
                distance_m=distance_m,
                similarity_score=min(1.0, score),
                reasons=reasons,
                location_lat=float(lat_value) if lat_value is not None else None,
                location_lon=float(lon_value) if lon_value is not None else None,
            )
        )
    candidates.sort(key=lambda c: c.similarity_score, reverse=True)
    return candidates[:limit]


def merge_is_ambiguous(candidates: list[DuplicateCandidate]) -> bool:
    if len(candidates) < 2:
        return False
    top = candidates[0].similarity_score
    second = candidates[1].similarity_score
    return (top - second) < 0.1
