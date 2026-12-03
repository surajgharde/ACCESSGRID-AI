"""Public government-structure schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from app.schemas.common import ORMModel


class CityOut(ORMModel):
    id: uuid.UUID
    name: str
    state: str
    country: str
    code: str
    timezone: str
    is_demo: bool
    center_lat: float | None = None
    center_lon: float | None = None


class WardOut(ORMModel):
    id: uuid.UUID
    city_id: uuid.UUID
    name: str
    code: str
    is_demo: bool


class DepartmentOut(ORMModel):
    id: uuid.UUID
    city_id: uuid.UUID
    name: str
    code: str
    description: str | None = None
    contact_note: str | None = None
    is_active: bool
    is_demo: bool


class JurisdictionOut(ORMModel):
    id: uuid.UUID
    city_id: uuid.UUID
    ward_id: uuid.UUID | None = None
    name: str
    code: str
    is_demo: bool


class KnowledgeDocumentOut(ORMModel):
    id: uuid.UUID
    title: str
    source_url: str
    publisher: str
    published_at: object | None = None
    doc_type: str
    provenance: str
    is_demo: bool
    created_at: datetime
