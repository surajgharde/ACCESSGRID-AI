"""Public civic issue, timeline and confirmation schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models.enums import (
    AssignmentStatus,
    EdgeCondition,
    IssueStatus,
    MediaType,
    MobilityType,
    Severity,
    VerificationOutcome,
)
from app.schemas.common import GeoPoint, ORMModel


class PublicMediaOut(BaseModel):
    id: uuid.UUID
    media_type: MediaType
    mime_type: str
    url: str | None = None
    approved_at: datetime | None = None


class IssueTimelineEntry(BaseModel):
    id: uuid.UUID
    previous_status: IssueStatus | None
    new_status: IssueStatus
    actor_category: str
    reason: str | None = None
    created_at: datetime
    evidence_media_id: uuid.UUID | None = None


class IssuePublicOut(BaseModel):
    id: uuid.UUID
    public_reference: str
    title: str
    description: str
    category: str
    subcategory: str | None
    severity: Severity
    status: IssueStatus
    location: GeoPoint
    address_text: str | None
    city_name: str | None = None
    ward_name: str | None = None
    department_name: str | None = None
    confirmation_count: int
    report_count: int
    first_reported_at: datetime
    last_verified_at: datetime | None
    resolved_at: datetime | None
    created_at: datetime
    updated_at: datetime
    is_demo: bool
    public_media: list[PublicMediaOut] = Field(default_factory=list)
    evidence_freshness: str = "UNKNOWN"
    last_verification_outcome: VerificationOutcome | None = None


class IssueDetailPublicOut(IssuePublicOut):
    timeline: list[IssueTimelineEntry] = Field(default_factory=list)
    affected_mobility_profiles: list[MobilityType] = Field(default_factory=list)
    possible_hazards: list[str] = Field(default_factory=list)
    linked_report_count: int = 0
    map_notice: str = (
        "Infrastructure observations are community/municipal reports. Unknown conditions remain unknown; "
        "ACCESSGRID AI does not guarantee physical safety or accessibility."
    )


class IssueConfirmationRequest(BaseModel):
    comment: str | None = Field(default=None, max_length=1000)
    media_id: uuid.UUID | None = None


class IssueConfirmationOut(BaseModel):
    issue_id: uuid.UUID
    confirmation_count: int
    confirmed_at: datetime
    already_confirmed: bool = False


class PublicIssueMapFeature(BaseModel):
    type: str = "Feature"
    geometry: dict[str, Any]
    properties: dict[str, Any]


class PublicIssueFeatureCollection(BaseModel):
    type: str = "FeatureCollection"
    features: list[PublicIssueMapFeature]
    count: int
    truncated: bool = False


class AuthorityIssueOut(BaseModel):
    id: uuid.UUID
    public_reference: str
    title: str
    description: str
    category: str
    subcategory: str | None
    severity: Severity
    status: IssueStatus
    is_public: bool
    location: GeoPoint
    address_text: str | None
    city_id: uuid.UUID
    city_name: str | None = None
    ward_id: uuid.UUID | None
    ward_name: str | None = None
    jurisdiction_id: uuid.UUID | None
    jurisdiction_name: str | None = None
    department_id: uuid.UUID | None
    department_name: str | None = None
    confirmation_count: int
    report_count: int
    reopened_count: int
    priority_score: float | None
    priority_breakdown: dict = Field(default_factory=dict)
    first_reported_at: datetime
    last_verified_at: datetime | None
    resolved_at: datetime | None
    created_at: datetime
    updated_at: datetime
    is_demo: bool
    assigned_officer_id: uuid.UUID | None = None
    assigned_officer_name: str | None = None
    assignment_id: uuid.UUID | None = None
    assignment_status: AssignmentStatus | None = None
    assignment_sla_due_at: datetime | None = None
    allowed_next_statuses: list[str] = Field(default_factory=list)
    latest_verification: dict | None = None


class AuthorityIssueDetailOut(AuthorityIssueOut):
    timeline: list[IssueTimelineEntry] = Field(default_factory=list)
    comments: list[dict] = Field(default_factory=list)
    linked_reports: list[dict] = Field(default_factory=list)
    edge_links: list[dict] = Field(default_factory=list)
    internal_reporters: list[dict] = Field(default_factory=list)
    public_media: list[PublicMediaOut] = Field(default_factory=list)
    private_media: list[dict] = Field(default_factory=list)


class IssueEdgeLinkOut(BaseModel):
    edge_id: uuid.UUID
    match_status: str
    confidence: float
    distance_m: float | None
    name: str | None = None
    condition: EdgeCondition | None = None
