"""Municipal workflow, prioritization, simulation and verification schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import (
    CostSource,
    ExternalSubmissionStatus,
    GovernmentChannel,
    IssueStatus,
    MobilityType,
    RepairPlanStatus,
    Severity,
    SimulationStatus,
    VerificationOutcome,
)
from app.schemas.common import GeoPoint
from app.schemas.issues import PublicMediaOut


class AssignIssueRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    officer_id: uuid.UUID
    reason: str | None = Field(default=None, max_length=1000)
    sla_days: int | None = Field(default=None, ge=1, le=365)


class AssignmentDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    accept: bool
    reason: str | None = Field(default=None, max_length=1000)


class IssueTransitionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    new_status: IssueStatus
    reason: str | None = Field(default=None, max_length=2000)
    evidence_media_id: uuid.UUID | None = None


class CompletionEvidenceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    media_id: uuid.UUID
    notes: str | None = Field(default=None, max_length=2000)
    taken_at: datetime | None = None
    location: GeoPoint | None = None


class VerificationDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcome: VerificationOutcome
    notes: str = Field(min_length=3, max_length=3000)

    @field_validator("outcome")
    @classmethod
    def _allowed(cls, value: VerificationOutcome) -> VerificationOutcome:
        if value == VerificationOutcome.PENDING:
            raise ValueError("A human verification decision must have a terminal outcome")
        return value


class IssueCommentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body: str = Field(min_length=2, max_length=4000)
    visibility: Literal["PUBLIC", "INTERNAL"] = "INTERNAL"


class PriorityOverrideRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    score: float = Field(ge=0, le=100)
    reason: str = Field(min_length=3, max_length=1000)


class PriorityOut(BaseModel):
    issue_id: uuid.UUID
    priority_score: float
    computed_score: float | None = None
    breakdown: dict[str, Any]
    main_factors: list[str]
    missing_evidence: list[str]
    recommended_action: str
    manual_override: dict | None = None
    formula_version: str = "v1"
    assumptions: list[str] = Field(default_factory=list)
    weights: dict[str, float] = Field(default_factory=dict)


class RepairCandidateCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    issue_id: uuid.UUID
    action: str = Field(min_length=5, max_length=500)
    estimated_cost: float | None = Field(default=None, ge=0)
    cost_source: CostSource | None = None
    currency: str = Field(default="INR", max_length=8)
    notes: str | None = Field(default=None, max_length=2000)
    assumptions: dict[str, Any] = Field(default_factory=dict)

    @field_validator("cost_source")
    @classmethod
    def _cost_source(cls, value):
        return value


class RepairCandidateOut(BaseModel):
    id: uuid.UUID
    issue_id: uuid.UUID
    issue_reference: str | None = None
    issue_title: str | None = None
    issue_severity: str | None = None
    action: str
    estimated_cost: float | None
    currency: str
    cost_source: str | None
    status: str
    notes: str | None
    created_at: datetime
    is_demo: bool = False


class SimulationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=3, max_length=200)
    candidate_ids: list[uuid.UUID] = Field(min_length=1, max_length=50)
    profiles: list[MobilityType] = Field(
        default_factory=lambda: [MobilityType.GENERAL, MobilityType.WHEELCHAIR],
        max_length=4,
    )
    mobility_priorities: dict[str, float] = Field(default_factory=dict)
    destination_type_priorities: dict[str, float] = Field(default_factory=dict)


class SimulationOut(BaseModel):
    id: uuid.UUID
    name: str
    status: SimulationStatus
    profiles: list[str]
    candidate_ids: list[str]
    metrics: dict[str, Any]
    solver_status: str | None
    duration_ms: int | None
    error_message: str | None
    created_at: datetime
    is_demo: bool


class RepairPlanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=3, max_length=200)
    budget: float = Field(ge=0)
    candidate_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)
    profiles: list[MobilityType] = Field(
        default_factory=lambda: [MobilityType.GENERAL, MobilityType.WHEELCHAIR],
        max_length=4,
    )
    mobility_priorities: dict[str, float] = Field(default_factory=dict)
    destination_type_priorities: dict[str, float] = Field(default_factory=dict)


class RepairPlanItemOut(BaseModel):
    candidate_id: uuid.UUID
    issue_id: uuid.UUID | None = None
    issue_reference: str | None = None
    cost: float
    included: bool
    rationale: str | None
    marginal_benefit: dict = Field(default_factory=dict)


class RepairPlanOut(BaseModel):
    id: uuid.UUID
    name: str
    budget: float
    status: RepairPlanStatus
    objective: str
    total_estimated_cost: float
    remaining_budget: float
    solver_status: str
    optimality: str
    metrics: dict[str, Any]
    assumptions: dict[str, Any]
    created_at: datetime
    items: list[RepairPlanItemOut] = Field(default_factory=list)
    baselines: dict[str, Any] = Field(default_factory=dict)


class ExternalSubmissionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    channel: GovernmentChannel


class ExternalSubmissionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ExternalSubmissionStatus
    external_reference: str | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=1000)


class ExternalSubmissionOut(BaseModel):
    id: uuid.UUID
    issue_id: uuid.UUID
    channel: str
    status: str
    external_reference: str | None
    error_message: str | None
    payload: dict = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class VerificationEventOut(BaseModel):
    id: uuid.UUID
    issue_id: uuid.UUID
    verification_type: str
    outcome: str
    ai_output: dict = Field(default_factory=dict)
    notes: str | None
    evidence_media_id: uuid.UUID | None
    decided_by: uuid.UUID | None
    decided_at: datetime | None
    created_at: datetime


class NotificationOut(BaseModel):
    id: uuid.UUID
    type: str
    title: str
    body: str
    payload: dict
    read_at: datetime | None
    created_at: datetime


class PublicMediaWithUrls(BaseModel):
    media: list[PublicMediaOut]


class AssignmentOut(BaseModel):
    id: uuid.UUID
    issue_id: uuid.UUID
    issue_public_reference: str | None = None
    issue_title: str | None = None
    officer_id: uuid.UUID
    officer_name: str | None = None
    status: str
    reason: str | None
    assigned_at: datetime
    responded_at: datetime | None
    sla_due_at: datetime | None
    is_demo: bool = False


class MediaModerationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approve: bool
    note: str | None = Field(default=None, max_length=1000)


class RequestInfoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=3, max_length=2000)


class LinkReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report_id: uuid.UUID
    link_type: Literal["DUPLICATE", "EVIDENCE", "MANUAL"] = "EVIDENCE"
    notes: str | None = Field(default=None, max_length=1000)


class EdgeLinkDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirm: bool
    notes: str | None = Field(default=None, max_length=1000)


class IssueAttributeUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    severity: Severity | None = None
    location: GeoPoint | None = None
    address_text: str | None = Field(default=None, max_length=500)
    title: str | None = Field(default=None, min_length=3, max_length=220)
    description: str | None = Field(default=None, min_length=10, max_length=8000)
    reason: str = Field(min_length=3, max_length=1000)
