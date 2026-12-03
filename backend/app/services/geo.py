"""PostGIS-backed spatial helpers."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass

from geoalchemy2 import Geometry
from geoalchemy2.functions import ST_GeogFromText
from sqlalchemy import cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.government import City, Jurisdiction, Ward
from app.schemas.common import BBox, GeoPoint


def lat_expr(column):
    """Latitude of a PostGIS geography column.

    ST_Y only accepts geometry, so all geography-derived coordinates are cast
    explicitly. This keeps WGS84 points as geography at rest while exposing
    numeric coordinates safely to the API.
    """
    return func.ST_Y(cast(column, Geometry))


def lon_expr(column):
    return func.ST_X(cast(column, Geometry))


@dataclass(frozen=True)
class ResolvedLocation:
    city_id: uuid.UUID
    city_name: str
    ward_id: uuid.UUID | None
    ward_name: str | None
    jurisdiction_id: uuid.UUID | None
    jurisdiction_name: str | None


async def resolve_location(db: AsyncSession, point: GeoPoint) -> ResolvedLocation | None:
    """Point-in-polygon jurisdiction resolution. Never guesses a city."""
    point_geog = ST_GeogFromText(point.to_ewkt())
    city_result = await db.execute(
        select(City).where(
            City.boundary.is_not(None),
            func.ST_Covers(City.boundary, point_geog),
        )
    )
    city = city_result.scalars().first()
    if city is None:
        return None
    ward_result = await db.execute(
        select(Ward)
        .where(Ward.city_id == city.id, Ward.boundary.is_not(None), func.ST_Covers(Ward.boundary, point_geog))
        .order_by(Ward.created_at)
    )
    ward = ward_result.scalars().first()
    jurisdiction_result = await db.execute(
        select(Jurisdiction)
        .where(
            Jurisdiction.city_id == city.id,
            Jurisdiction.boundary.is_not(None),
            func.ST_Covers(Jurisdiction.boundary, point_geog),
        )
        .order_by(Jurisdiction.created_at)
    )
    jurisdiction = jurisdiction_result.scalars().first()
    return ResolvedLocation(
        city_id=city.id,
        city_name=city.name,
        ward_id=ward.id if ward else None,
        ward_name=ward.name if ward else None,
        jurisdiction_id=jurisdiction.id if jurisdiction else None,
        jurisdiction_name=jurisdiction.name if jurisdiction else None,
    )


def point_geography(point: GeoPoint):
    return ST_GeogFromText(point.to_ewkt())


def bbox_polygon(bbox: BBox) -> str:
    return (
        f"SRID=4326;POLYGON(({bbox.min_lon} {bbox.min_lat},"
        f"{bbox.max_lon} {bbox.min_lat},{bbox.max_lon} {bbox.max_lat},"
        f"{bbox.min_lon} {bbox.max_lat},{bbox.min_lon} {bbox.min_lat}))"
    )


def extract_point(row) -> GeoPoint | None:
    """Accept (lat, lon) columns or a GeoJSON/WKT point and normalise."""
    if row is None:
        return None
    if isinstance(row, GeoPoint):
        return row
    if isinstance(row, dict):
        return GeoPoint(lat=row["lat"], lon=row["lon"])
    if isinstance(row, (tuple, list)) and len(row) >= 2 and row[0] is not None:
        return GeoPoint(lat=float(row[0]), lon=float(row[1]))
    text = str(row)
    if text.startswith("SRID="):
        text = text.split(";", 1)[1]
    if text.startswith("POINT("):
        lon, lat = text[6:-1].split()
        return GeoPoint(lat=float(lat), lon=float(lon))
    if text.startswith("{"):
        data = json.loads(text)
        if data.get("type") == "Point":
            lon, lat = data["coordinates"][:2]
            return GeoPoint(lat=float(lat), lon=float(lon))
    return None


async def point_of(db: AsyncSession, table, point_column, record_id) -> tuple[float, float] | None:
    result = await db.execute(
        select(lat_expr(point_column), lon_expr(point_column)).where(table.id == record_id)
    )
    row = result.first()
    if row is None or row[0] is None:
        return None
    return float(row[0]), float(row[1])
