"""Strict schemas for AI input/output.

Gemini outputs are untrusted structured data. These schemas are validated
again server-side; AI-reported confidence is qualitative and never presented
as a calibrated probability. Coordinates, dimensions, costs, affected citizen
counts and legal conclusions are intentionally not representable.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.enums import ISSUE_CATEGORIES, IssueCategory, MobilityType, Severity


class IssueDuration(StrEnum):
    TEMPORARY = "TEMPORARY"
    PERSISTENT = "PERSISTENT"
    UNKNOWN = "UNKNOWN"


class QualitativeConfidence(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class ObservedIssue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: IssueCategory
    subcategory: str = Field(max_length=80)
    title: str = Field(min_length=3, max_length=140)
    description: str = Field(min_length=10, max_length=2000)
    visible_evidence: list[str] = Field(default_factory=list, max_length=10)
    severity: Severity = Severity.UNKNOWN
    severity_rationale: str = Field(default="", max_length=800)
    affected_mobility_profiles: list[MobilityType] = Field(default_factory=list)
    duration: IssueDuration = IssueDuration.UNKNOWN
    possible_public_hazards: list[str] = Field(default_factory=list, max_length=8)
    recommended_investigation: str = Field(default="", max_length=800)
    suggested_department_category: str | None = Field(default=None, max_length=120)
    confidence: QualitativeConfidence = QualitativeConfidence.LOW
    uncertainty_notes: list[str] = Field(default_factory=list, max_length=10)
    missing_information: list[str] = Field(default_factory=list, max_length=10)
    evidence_references: list[str] = Field(default_factory=list, max_length=10)
    requires_human_review: bool = True

    @model_validator(mode="after")
    def _validate_taxonomy(self) -> "ObservedIssue":
        allowed = ISSUE_CATEGORIES.get(self.category.value)
        if allowed is None or self.subcategory not in allowed:
            raise ValueError(
                f"subcategory '{self.subcategory}' is not valid for category '{self.category.value}'"
            )
        return self


class AnalysisModerationFlags(BaseModel):
    model_config = ConfigDict(extra="forbid")

    may_contain_people: bool = False
    may_contain_identifying_text: bool = False
    may_be_unrelated_to_infrastructure: bool = False
    may_contain_graphic_content: bool = False
    notes: list[str] = Field(default_factory=list, max_length=8)


class AIAnalysisOutput(BaseModel):
    """Top-level Gemini response contract."""

    model_config = ConfigDict(extra="forbid")

    observations: list[ObservedIssue] = Field(min_length=1, max_length=5)
    primary_observation_index: int = Field(ge=0)
    language_detected: str = Field(default="unknown", max_length=16)
    translated_description: str | None = Field(default=None, max_length=2000)
    location_notes: str = Field(default="", max_length=800)
    moderation_flags: AnalysisModerationFlags = Field(default_factory=AnalysisModerationFlags)
    overall_requires_human_review: bool = True
    uncertainty_summary: str = Field(default="", max_length=1200)
    model_notes: str = Field(default="", max_length=1200)

    @model_validator(mode="after")
    def _primary_index(self) -> "AIAnalysisOutput":
        if self.primary_observation_index >= len(self.observations):
            raise ValueError("primary_observation_index is out of range")
        return self


class EvidenceComparisonOutput(BaseModel):
    """Gemini before/after comparison contract.

    The model cannot certify accessibility; a human decision is always needed.
    """

    model_config = ConfigDict(extra="forbid")

    same_location_assessment: Literal["LIKELY_SAME", "UNCERTAIN", "LIKELY_DIFFERENT"]
    same_location_reasoning: str = Field(default="", max_length=800)
    visible_changes: list[str] = Field(default_factory=list, max_length=10)
    remaining_infrastructure_problems: list[str] = Field(default_factory=list, max_length=10)
    evidence_limitations: list[str] = Field(default_factory=list, max_length=10)
    suggested_outcome: Literal[
        "VERIFIED_RESOLVED",
        "PARTIALLY_RESOLVED",
        "NOT_RESOLVED",
        "INSUFFICIENT_EVIDENCE",
    ]
    required_human_checks: list[str] = Field(default_factory=list, max_length=10)
    can_certify_accessibility: bool = False
    notes: str = Field(default="", max_length=1000)

    @model_validator(mode="after")
    def _never_certify(self) -> "EvidenceComparisonOutput":
        if self.can_certify_accessibility:
            raise ValueError("AI output may not certify physical accessibility")
        return self


class KnowledgeCitation(BaseModel):
    document_id: str
    title: str
    publisher: str
    source_url: str
    published_at: str | None
    provenance: str
    chunk_index: int
    relevance: float


class AIAnalysisMeta(BaseModel):
    mode: str
    model: str | None
    duration_ms: int
    tokens_input: int | None = None
    tokens_output: int | None = None
    attempt: int = 1
