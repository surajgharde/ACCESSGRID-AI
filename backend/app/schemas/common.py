"""Shared response schemas."""

from __future__ import annotations

import math
from datetime import datetime
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field, field_validator

T = TypeVar("T")


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class PaginationMeta(BaseModel):
    page: int
    page_size: int
    total: int
    total_pages: int
    has_next: bool


class Page(BaseModel, Generic[T]):
    items: list[T]
    pagination: PaginationMeta

    @classmethod
    def build(cls, items: list[T], page: int, page_size: int, total: int) -> "Page[T]":
        total_pages = math.ceil(total / page_size) if page_size else 0
        return cls(
            items=items,
            pagination=PaginationMeta(
                page=page,
                page_size=page_size,
                total=total,
                total_pages=total_pages,
                has_next=page < total_pages,
            ),
        )


class GeoPoint(BaseModel):
    """WGS84 point. Latitude/longitude are validated, never free text."""

    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)

    def to_ewkt(self) -> str:
        return f"SRID=4326;POINT({self.lon} {self.lat})"

    @classmethod
    def from_lonlat(cls, lon: float, lat: float) -> "GeoPoint":
        return cls(lat=lat, lon=lon)


class BBox(BaseModel):
    min_lon: float = Field(ge=-180, le=180)
    min_lat: float = Field(ge=-90, le=90)
    max_lon: float = Field(ge=-180, le=180)
    max_lat: float = Field(ge=-90, le=90)

    @field_validator("max_lon")
    @classmethod
    def _lon_order(cls, value: float) -> float:
        return value

    def model_post_init(self, __context) -> None:
        if self.max_lon <= self.min_lon or self.max_lat <= self.min_lat:
            raise ValueError("Invalid bounding box ordering")

    @classmethod
    def parse(cls, raw: str) -> "BBox":
        try:
            parts = [float(p) for p in raw.split(",")]
        except ValueError as exc:
            raise ValueError("bbox must be min_lon,min_lat,max_lon,max_lat") from exc
        if len(parts) != 4:
            raise ValueError("bbox must have four comma-separated numbers")
        return cls(min_lon=parts[0], min_lat=parts[1], max_lon=parts[2], max_lat=parts[3])


class TimestampedOut(ORMModel):
    created_at: datetime


class MessageResponse(BaseModel):
    message: str


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: object | None = None
    request_id: str | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail
