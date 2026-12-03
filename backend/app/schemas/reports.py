"""Citizen report, media and AI-draft API schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.ai.schemas import AIAnalysisOutput
from app.models.enums import (
    AnalysisStatus,
    IssueCategory,
    MediaType,
    MobilityType,
    PublicMediaStatus,
    RedactionStatus,
    ReportStatus,
    Severity,
)
from app.schemas.common import GeoPoint, ORMModel


class MediaOut(ORMModel):
    id: uuid.UUID
    report_id: uuid.UUID | None
    media_type: MediaType
    mime_type: str
    size_bytes: int
    public_status: PublicMediaStatus
    redaction_status: RedactionStatus
    media_metadata: dict = Field(default_factory=dict)
    created_at: datetime


class MediaSignedUrlOut(BaseModel):
    media_id: uuid.UUID
    url: str
    expires_in: int
    public: bool


class ReportCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=220)
    description: str | None = Field(default=None, max_length=5000)
    language: str = Field(default="en", max_length=8)
    location: GeoPoint | None = None
    address_text: str | None = Field(default=None, max_length=500)
    gps_consent: bool = False
    media_ids: list[uuid.UUID] = Field(default_factory=list, max_length=6)
    attributes: dict[str, Any] = Field(default_factory=dict)


class ReportUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=220)
    description: str | None = Field(default=None, max_length=5000)
    language: str | None = Field(default=None, max_length=8)
    location: GeoPoint | None = None
    address_text: str | None = Field(default=None, max_length=500)
    gps_consent: bool | None = None
    media_ids: list[uuid.UUID] | None = Field(default=None, max_length=6)


class AnalysisRunOut(ORMModel):
    id: uuid.UUID
    status: AnalysisStatus
    mode: str
    model: str | None
    error_code: str | None
    error_message: str | None
    duration_ms: int | None
    tokens_input: int | None
    tokens_output: int | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime


class ReporterRef(BaseModel):
    """Only returned to the owner and authorities, never on public endpoints."""

    id: uuid.UUID
    full_name: str
    email: str


class ReportOut(BaseModel):
    id: uuid.UUID
    status: ReportStatus
    title: str | None
    description: str | None
    language: str
    location: GeoPoint | None
    address_text: str | None
    gps_consent: bool
    city_id: uuid.UUID | None
    ward_id: uuid.UUID | None
    jurisdiction_id: uuid.UUID | None
    submitted_at: datetime | None
    citizen_confirmed_at: datetime | None
    is_demo: bool
    created_at: datetime
    updated_at: datetime
    media: list[MediaOut] = Field(default_factory=list)
    latest_analysis: AnalysisRunOut | None = None
    duplicate_candidates: list[dict] = Field(default_factory=list)
    routing: dict | None = None
    reporter: ReporterRef | None = None


class DraftOut(BaseModel):
    report_id: uuid.UUID
    report_status: ReportStatus
    analysis_run_id: uuid.UUID | None
    analysis_status: AnalysisStatus | None
    mode: str | None = None
    draft: AIAnalysisOutput | None
    citizen_corrections: list[dict] | None = None
    duplicate_candidates: list[dict] = Field(default_factory=list)
    routing: dict | None = None
    requires_human_review: bool = True
    disclaimers: list[str] = Field(default_factory=list)


class DraftObservationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    index: int = Field(ge=0, le=4)
    title: str | None = Field(default=None, max_length=140)
    description: str | None = Field(default=None, max_length=2000)
    category: IssueCategory | None = None
    subcategory: str | None = Field(default=None, max_length=80)
    severity: Severity | None = None
    affected_mobility_profiles: list[MobilityType] | None = None


class DraftUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    observations: list[DraftObservationUpdate] = Field(min_length=1, max_length=5)
    primary_observation_index: int | None = Field(default=None, ge=0, le=4)


class ConfirmReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    accept: bool
    duplicate_issue_id: uuid.UUID | None = None
    note: str | None = Field(default=None, max_length=1000)


class DuplicateCandidateOut(BaseModel):
    issue_id: uuid.UUID
    public_reference: str
    title: str
    category: str
    subcategory: str | None
    status: str
    severity: str
    distance_m: float | None
    similarity_score: float
    reasons: list[str]
    location: GeoPoint | None
    last_verified_at: datetime | None


class MediaUploadOut(BaseModel):
    media: MediaOut
    report_id: uuid.UUID | None
    message: str = "Media stored privately; publication requires moderation"


class ReportListOut(BaseModel):
    id: uuid.UUID
    status: ReportStatus
    title: str | None
    category: str | None
    location: GeoPoint | None
    created_at: datetime
    submitted_at: datetime | None
    linked_issue_id: uuid.UUID | None = None
    is_demo: bool


class ModerationDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approve: bool
    reason: str | None = Field(default=None, max_length=1000)
    publish_media_ids: list[uuid.UUID] = Field(default_factory=list)


class ReportRejectionRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)


class ReportConfirmationOut(BaseModel):
    report: ReportOut
    issue: dict | None = None
