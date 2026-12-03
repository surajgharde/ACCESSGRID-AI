"""Routing and mobility-impact schemas."""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import MobilityType
from app.schemas.common import GeoPoint


class RouteSegment(BaseModel):
    edge_id: str
    name: str | None = None
    distance_m: float
    condition: str
    surface: str | None = None
    width_m: float | None = None
    is_stairs: bool | None = None
    has_ramp: bool | None = None
    verification_status: str
    evidence_age_days: int | None = None
    issues: list[dict[str, Any]] = Field(default_factory=list)
    cost_factors: list[str] = Field(default_factory=list)


class RouteOut(BaseModel):
    available: bool
    kind: str
    profile: MobilityType
    distance_m: float | None = None
    duration_minutes: float | None = None
    geometry: list[list[float]] = Field(default_factory=list)
    segments: list[RouteSegment] = Field(default_factory=list)
    known_obstacles: list[dict[str, Any]] = Field(default_factory=list)
    avoided_barriers: list[str] = Field(default_factory=list)
    unknown_condition_segments: list[dict[str, Any]] = Field(default_factory=list)
    explanation: list[str] = Field(default_factory=list)
    accessibility_aware: bool = True


class RoutePlanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    origin: GeoPoint
    destination: GeoPoint
    profile: MobilityType = MobilityType.GENERAL
    city_id: uuid.UUID | None = None
    preferences: dict[str, Any] = Field(default_factory=dict)


class RoutePlanResponse(BaseModel):
    profile: MobilityType
    recommended: RouteOut | None
    baseline: RouteOut | None
    alternative: RouteOut | None = None
    no_route_reason: str | None = None
    origin_snap_distance_m: float | None = None
    destination_snap_distance_m: float | None = None
    disclaimers: list[str] = Field(
        default_factory=lambda: [
            "ACCESSGRID does not guarantee that a route is physically safe or fully accessible.",
            "Unknown infrastructure conditions remain unknown and are reported as such.",
            "Field conditions can change after the most recent observation.",
        ]
    )


class AlternativesResponse(BaseModel):
    profile: MobilityType
    routes: list[RouteOut]
    no_route_reason: str | None = None


class MobilityImpactOut(BaseModel):
    issue_id: uuid.UUID
    available: bool
    reason: str | None = None
    profiles: dict[str, dict[str, Any]] = Field(default_factory=dict)
    observed_facts: dict[str, Any] = Field(default_factory=dict)
    modelled_estimates: dict[str, Any] = Field(default_factory=dict)
    assumptions: list[str] = Field(default_factory=list)
    disclaimer: str = (
        "Modelled journeys are graph estimates, not counts of real people. "
        "They depend on incomplete infrastructure data and documented assumptions."
    )


class AccessibilitySummaryOut(BaseModel):
    ward_id: uuid.UUID
    ward_name: str | None
    city_id: uuid.UUID | None
    available: bool
    reason: str | None = None
    profiles: dict[str, dict[str, Any]] = Field(default_factory=dict)
    active_issue_count: int = 0
    assumptions: list[str] = Field(default_factory=list)
    disclaimer: str = (
        "Coverage is a deterministic graph model over available infrastructure data, "
        "not a guarantee of real-world accessibility."
    )
