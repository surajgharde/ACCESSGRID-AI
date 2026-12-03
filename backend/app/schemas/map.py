"""Geospatial map API schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class GeoFeature(BaseModel):
    type: str = "Feature"
    geometry: dict[str, Any]
    properties: dict[str, Any]


class GeoFeatureCollection(BaseModel):
    type: str = "FeatureCollection"
    features: list[GeoFeature] = Field(default_factory=list)
    count: int
    truncated: bool = False
    clustered: bool = False
    attribution: str = (
        "Pedestrian network derived from OpenStreetMap where imported. "
        "© OpenStreetMap contributors (ODbL). Demo fixtures are synthetic."
    )


class TileLayerOut(BaseModel):
    url: str
    attribution: str
    max_zoom: int


class BasemapOut(BaseModel):
    id: str
    name: str
    imagery: bool
    layers: list[TileLayerOut]


class MapConfigOut(BaseModel):
    center: list[float]
    zoom: int
    city_name: str | None
    city_id: str | None
    is_demo: bool
    basemaps: list[BasemapOut]
    imagery_notice: str = "Satellite imagery may be old; it does not show live conditions or certify accessibility."


class MapPlaceOut(BaseModel):
    id: str
    name: str
    city_id: str
    lat: float
    lon: float
    is_demo: bool


class PublicMapSummary(BaseModel):
    public_issues: int
    demo_issues: int
    recorded_issues: int
    resolved_issues: int
    areas: int
    destinations: int
