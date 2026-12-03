"""Public civic map API and live SSE event stream."""

from __future__ import annotations

import asyncio
import json
import uuid

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ValidationError
from app.db.session import get_db
from app.models.enums import DestinationType, EdgeCondition, IssueCategory, IssueStatus, Severity
from app.schemas.common import BBox
from app.schemas.issues import IssueDetailPublicOut
from app.schemas.map import GeoFeatureCollection, MapConfigOut, MapPlaceOut, PublicMapSummary
from app.services import issues as issue_service
from app.services import map as map_service
from app.services.events import subscribe_public_events

router = APIRouter(tags=["public map"])


def _bbox(raw: str | None) -> BBox | None:
    if not raw:
        return None
    try:
        return BBox.parse(raw)
    except ValueError as exc:
        raise ValidationError(f"Invalid bbox: {exc}", code="INVALID_BBOX") from exc


@router.get("/map/config", response_model=MapConfigOut)
async def map_config(db: AsyncSession = Depends(get_db)) -> MapConfigOut:
    from sqlalchemy import select
    from app.core.config import get_settings
    from app.models.government import City
    from app.services.map_config import basemaps

    settings = get_settings()
    city = await db.scalar(select(City).where(City.code == settings.default_city_code))
    if city is None:
        city = await db.scalar(select(City).order_by(City.name).limit(1))
    located = city is not None and city.center_lat is not None and city.center_lon is not None
    return MapConfigOut(
        center=[city.center_lon, city.center_lat] if located else [0, 20],
        zoom=12 if located else 2, city_name=city.name if city else None,
        city_id=str(city.id) if city else None, is_demo=city.is_demo if city else False,
        basemaps=basemaps(settings),
    )


@router.get("/map/places", response_model=list[MapPlaceOut])
async def map_places(
    city_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
) -> list[MapPlaceOut]:
    from sqlalchemy import select, func, cast
    from geoalchemy2 import Geometry
    from app.models.government import Ward

    center = func.ST_Centroid(cast(Ward.boundary, Geometry))
    query = select(Ward, func.ST_Y(center), func.ST_X(center)).where(Ward.boundary.is_not(None))
    if city_id:
        query = query.where(Ward.city_id == city_id)
    rows = (await db.execute(query.order_by(Ward.name).limit(200))).all()
    return [MapPlaceOut(id=str(ward.id), city_id=str(ward.city_id), name=ward.name,
                        lat=lat, lon=lon, is_demo=ward.is_demo)
            for ward, lat, lon in rows if lat is not None and lon is not None]


@router.get("/map/summary", response_model=PublicMapSummary)
async def map_summary(city_id: uuid.UUID | None = None, db: AsyncSession = Depends(get_db)) -> PublicMapSummary:
    from sqlalchemy import select, func
    from app.models.reporting import Issue
    from app.models.government import Ward
    from app.models.geospatial import EssentialDestination

    conditions = [Issue.is_public.is_(True), Issue.status.in_(issue_service.PUBLIC_EXPOSED_STATUSES)]
    if city_id:
        conditions.append(Issue.city_id == city_id)
    total, demo, resolved = (await db.execute(select(
        func.count(Issue.id), func.count(Issue.id).filter(Issue.is_demo.is_(True)),
        func.count(Issue.id).filter(Issue.status == IssueStatus.RESOLVED),
    ).where(*conditions))).one()
    areas = select(func.count(Ward.id))
    destinations = select(func.count(EssentialDestination.id))
    if city_id:
        areas = areas.where(Ward.city_id == city_id)
        destinations = destinations.where(EssentialDestination.city_id == city_id)
    return PublicMapSummary(public_issues=total, demo_issues=demo, recorded_issues=total-demo,
                            resolved_issues=resolved, areas=await db.scalar(areas) or 0,
                            destinations=await db.scalar(destinations) or 0)


@router.get("/map/issues", response_model=GeoFeatureCollection)
async def map_issues(
    bbox: str | None = Query(None, description="min_lon,min_lat,max_lon,max_lat"),
    category: IssueCategory | None = None,
    severity: Severity | None = None,
    issue_status: IssueStatus | None = Query(None, alias="status"),
    ward_id: uuid.UUID | None = None,
    city_id: uuid.UUID | None = None,
    search: str | None = Query(None, max_length=120),
    include_resolved: bool = True,
    limit: int = Query(400, ge=1, le=2000),
    cluster: bool = Query(False),
    zoom: int = Query(12, ge=0, le=22),
    include_media: bool = True,
    include_demo: bool = True,
    db: AsyncSession = Depends(get_db),
) -> GeoFeatureCollection:
    return await map_service.issue_features(
        db,
        bbox=_bbox(bbox),
        category=category.value if category else None,
        severity=severity.value if severity else None,
        status=issue_status.value if issue_status else None,
        ward_id=ward_id,
        city_id=city_id,
        search=search,
        include_resolved=include_resolved,
        limit=limit,
        cluster=cluster,
        zoom=zoom,
        include_media=include_media,
        include_demo=include_demo,
    )


@router.get("/map/issues/{issue_id}", response_model=IssueDetailPublicOut)
async def map_issue_detail(
    issue_id: uuid.UUID, db: AsyncSession = Depends(get_db)
) -> IssueDetailPublicOut:
    issue = await issue_service.get_public_issue(db, issue_id)
    result = await issue_service.serialize_public_issue(db, issue, detail=True)
    assert isinstance(result, IssueDetailPublicOut)
    return result


@router.get("/map/destinations", response_model=GeoFeatureCollection)
async def map_destinations(
    bbox: str | None = Query(None),
    destination_type: DestinationType | None = None,
    city_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
) -> GeoFeatureCollection:
    return await map_service.destination_features(
        db,
        bbox=_bbox(bbox),
        destination_type=destination_type.value if destination_type else None,
        city_id=city_id,
    )


@router.get("/map/infrastructure", response_model=GeoFeatureCollection)
async def map_infrastructure(
    bbox: str | None = Query(None),
    city_id: uuid.UUID | None = None,
    condition: EdgeCondition | None = None,
    include_unknown: bool = True,
    db: AsyncSession = Depends(get_db),
) -> GeoFeatureCollection:
    return await map_service.infrastructure_features(
        db,
        bbox=_bbox(bbox),
        city_id=city_id,
        condition=condition.value if condition else None,
        include_unknown=include_unknown,
    )


def _event_matches(event_data: dict, bbox: BBox | None, category: str | None) -> bool:
    if category and event_data.get("category") != category:
        return False
    if bbox is not None:
        location = event_data.get("location")
        if not location:
            return False
        lat, lon = location.get("lat"), location.get("lon")
        if lat is None or lon is None:
            return False
        if not (
            bbox.min_lat <= lat <= bbox.max_lat and bbox.min_lon <= lon <= bbox.max_lon
        ):
            return False
    return True


@router.get("/map/events", summary="Server-Sent Events for public issue updates")
async def map_events(
    request: Request,
    bbox: str | None = Query(None),
    category: IssueCategory | None = None,
    last_event_id_header: str | None = Header(None, alias="Last-Event-ID"),
    last_event_id_query: str | None = Query(None, alias="last_event_id"),
) -> StreamingResponse:
    parsed_bbox = _bbox(bbox)
    category_value = category.value if category else None
    last_id = last_event_id_header or last_event_id_query

    async def stream():
        yield "retry: 3000\n: connected to ACCESSGRID public events\n\n"
        try:
            async for event in subscribe_public_events(last_id):
                if await request.is_disconnected():
                    break
                if event is None:
                    yield ": heartbeat\n\n"
                    continue
                if not event.type.startswith("issue."):
                    # Defense in depth: only public issue events may cross the
                    # public stream. Report/user events never do.
                    continue
                if not _event_matches(event.data, parsed_bbox, category_value):
                    continue
                payload = json.dumps(event.data, separators=(",", ":"), default=str)
                yield f"id: {event.id}\nevent: {event.type}\ndata: {payload}\n\n"
        except asyncio.CancelledError:
            return
        except Exception:  # pragma: no cover - stream teardown
            return

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
