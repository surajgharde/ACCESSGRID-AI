"""Civic report, AI run, consolidated issue and workflow models."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from geoalchemy2 import Geography
from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.models._types import enum_column, hnsw_index, jsonb_column, jsonb_list_column
from app.models.enums import (
    AnalysisStatus,
    AssignmentStatus,
    ExternalSubmissionStatus,
    IssueCategory,
    IssueStatus,
    LinkType,
    MediaType,
    PublicMediaStatus,
    RedactionStatus,
    ReportStatus,
    Severity,
    VerificationOutcome,
    VerificationType,
)

EMBEDDING_DIM = 768


class Report(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "reports"

    citizen_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    status: Mapped[ReportStatus] = enum_column(
        ReportStatus,
        "report_status",
        nullable=False,
        default=ReportStatus.DRAFT,
        server_default=ReportStatus.DRAFT.value,
        index=True,
    )
    title: Mapped[str | None] = mapped_column(String(220))
    description: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str] = mapped_column(
        String(8), nullable=False, default="en", server_default="en"
    )
    location = mapped_column(Geography(geometry_type="POINT", srid=4326))
    address_text: Mapped[str | None] = mapped_column(String(500))
    gps_consent: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    city_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("cities.id", ondelete="SET NULL"), index=True
    )
    ward_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("wards.id", ondelete="SET NULL"), index=True
    )
    jurisdiction_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("jurisdictions.id", ondelete="SET NULL"), index=True
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    citizen_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    moderation_note: Mapped[str | None] = mapped_column(Text)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM))
    is_demo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    attributes: Mapped[dict] = jsonb_column()

    __table_args__ = (
        hnsw_index("ix_reports_embedding_hnsw", "embedding"),
        Index("ix_reports_citizen_created", "citizen_id", "created_at"),
        Index("ix_reports_status_created", "status", "created_at"),
    )


class ReportMedia(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "report_media"

    report_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("reports.id", ondelete="SET NULL"), index=True
    )
    uploader_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    media_type: Mapped[MediaType] = enum_column(MediaType, "media_type", nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    original_filename: Mapped[str | None] = mapped_column(String(255))
    storage_key: Mapped[str] = mapped_column(String(512), unique=True, nullable=False)
    public_key: Mapped[str | None] = mapped_column(String(512), unique=True)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    perceptual_hash: Mapped[str | None] = mapped_column(String(32))
    media_metadata: Mapped[dict] = jsonb_column()
    public_status: Mapped[PublicMediaStatus] = enum_column(
        PublicMediaStatus,
        "public_media_status",
        nullable=False,
        default=PublicMediaStatus.PRIVATE,
        server_default=PublicMediaStatus.PRIVATE.value,
        index=True,
    )
    redaction_status: Mapped[RedactionStatus] = enum_column(
        RedactionStatus,
        "redaction_status",
        nullable=False,
        default=RedactionStatus.NOT_REQUIRED,
        server_default=RedactionStatus.NOT_REQUIRED.value,
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    moderation_note: Mapped[str | None] = mapped_column(Text)
    is_demo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )

    __table_args__ = (
        CheckConstraint("size_bytes > 0", name="media_size_positive"),
        Index("ix_report_media_report", "report_id"),
    )


class AIAnalysisRun(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "ai_analysis_runs"

    report_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[AnalysisStatus] = enum_column(
        AnalysisStatus,
        "ai_analysis_status",
        nullable=False,
        default=AnalysisStatus.PENDING,
        server_default=AnalysisStatus.PENDING.value,
    )
    mode: Mapped[str] = mapped_column(String(16), nullable=False)
    model: Mapped[str | None] = mapped_column(String(120))
    prompt_version: Mapped[str] = mapped_column(String(32), nullable=False, server_default="v1")
    attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    idempotency_key: Mapped[str | None] = mapped_column(String(120), unique=True)
    request_payload: Mapped[dict] = jsonb_column()
    raw_response: Mapped[str | None] = mapped_column(Text)
    structured_output: Mapped[dict] = jsonb_column()
    error_code: Mapped[str | None] = mapped_column(String(80))
    error_message: Mapped[str | None] = mapped_column(Text)
    tokens_input: Mapped[int | None] = mapped_column(Integer)
    tokens_output: Mapped[int | None] = mapped_column(Integer)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )

    __table_args__ = (
        Index("ix_ai_runs_report_created", "report_id", "created_at"),
        CheckConstraint("attempt >= 1", name="ai_attempt_positive"),
    )


class Issue(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "issues"

    public_reference: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(220), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[IssueCategory] = enum_column(
        IssueCategory, "issue_category", nullable=False, index=True
    )
    subcategory: Mapped[str | None] = mapped_column(String(80), index=True)
    severity: Mapped[Severity] = enum_column(
        Severity,
        "issue_severity",
        nullable=False,
        default=Severity.UNKNOWN,
        server_default=Severity.UNKNOWN.value,
        index=True,
    )
    status: Mapped[IssueStatus] = enum_column(
        IssueStatus,
        "issue_status",
        nullable=False,
        default=IssueStatus.SUBMITTED,
        server_default=IssueStatus.SUBMITTED.value,
        index=True,
    )
    is_public: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    city_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cities.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    ward_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("wards.id", ondelete="SET NULL"), index=True
    )
    jurisdiction_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("jurisdictions.id", ondelete="SET NULL"), index=True
    )
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("departments.id", ondelete="SET NULL"), index=True
    )
    location = mapped_column(Geography(geometry_type="POINT", srid=4326), nullable=False)
    address_text: Mapped[str | None] = mapped_column(String(500))
    first_reported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmation_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    report_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
    reopened_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    priority_score: Mapped[float | None] = mapped_column(Numeric(5, 2))
    priority_breakdown: Mapped[dict] = jsonb_column()
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM))
    created_by_ai: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    is_demo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    attributes: Mapped[dict] = jsonb_column()

    __table_args__ = (
        CheckConstraint("confirmation_count >= 0", name="confirmation_count_nonnegative"),
        CheckConstraint("report_count >= 1", name="report_count_positive"),
        CheckConstraint("reopened_count >= 0", name="reopened_count_nonnegative"),
        hnsw_index("ix_issues_embedding_hnsw", "embedding"),
        Index("ix_issues_city_status", "city_id", "status"),
        Index("ix_issues_public_status", "is_public", "status"),
    )


class IssueReportLink(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "issue_report_links"

    issue_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("issues.id", ondelete="CASCADE"), nullable=False, index=True
    )
    report_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    link_type: Mapped[LinkType] = enum_column(
        LinkType,
        "issue_report_link_type",
        nullable=False,
        default=LinkType.PRIMARY,
        server_default=LinkType.PRIMARY.value,
    )
    linked_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("issue_id", "report_id", name="uq_issue_report_links_pair"),
    )


class IssueConfirmation(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "issue_confirmations"

    issue_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("issues.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    comment: Mapped[str | None] = mapped_column(Text)
    media_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("report_media.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("issue_id", "user_id", name="uq_issue_confirmations_pair"),
    )


class IssueAssignment(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "issue_assignments"

    issue_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("issues.id", ondelete="CASCADE"), nullable=False, index=True
    )
    officer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("officers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    assigned_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[AssignmentStatus] = enum_column(
        AssignmentStatus,
        "assignment_status",
        nullable=False,
        default=AssignmentStatus.PENDING,
        server_default=AssignmentStatus.PENDING.value,
        index=True,
    )
    reason: Mapped[str | None] = mapped_column(Text)
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sla_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        Index(
            "uq_issue_assignments_active",
            "issue_id",
            unique=True,
            postgresql_where=text("status IN ('PENDING', 'ACCEPTED')"),
        ),
        Index("ix_issue_assignments_officer_status", "officer_id", "status"),
    )


class IssueStatusHistory(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "issue_status_history"

    issue_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("issues.id", ondelete="CASCADE"), nullable=False, index=True
    )
    previous_status: Mapped[IssueStatus | None] = enum_column(
        IssueStatus, "history_previous_status"
    )
    new_status: Mapped[IssueStatus] = enum_column(
        IssueStatus, "history_new_status", nullable=False
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    actor_role: Mapped[str | None] = mapped_column(String(64))
    reason: Mapped[str | None] = mapped_column(Text)
    evidence_media_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("report_media.id", ondelete="SET NULL")
    )
    attributes: Mapped[dict] = jsonb_column()
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False, index=True
    )

    __table_args__ = (
        Index("ix_issue_status_history_issue_created", "issue_id", "created_at"),
    )


class IssueComment(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "issue_comments"

    issue_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("issues.id", ondelete="CASCADE"), nullable=False, index=True
    )
    author_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    body: Mapped[str] = mapped_column(Text, nullable=False)
    visibility: Mapped[str] = mapped_column(
        String(16), nullable=False, default="PUBLIC", server_default="PUBLIC"
    )

    __table_args__ = (
        CheckConstraint("visibility IN ('PUBLIC', 'INTERNAL')", name="comment_visibility"),
    )


class VerificationEvent(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "verification_events"

    issue_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("issues.id", ondelete="CASCADE"), nullable=False, index=True
    )
    verification_type: Mapped[VerificationType] = enum_column(
        VerificationType, "verification_type", nullable=False
    )
    submitted_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    original_media_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("report_media.id", ondelete="SET NULL")
    )
    evidence_media_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("report_media.id", ondelete="SET NULL")
    )
    outcome: Mapped[VerificationOutcome] = enum_column(
        VerificationOutcome,
        "verification_outcome",
        nullable=False,
        default=VerificationOutcome.PENDING,
        server_default=VerificationOutcome.PENDING.value,
    )
    ai_output: Mapped[dict] = jsonb_column()
    notes: Mapped[str | None] = mapped_column(Text)
    decided_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evidence_taken_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evidence_location = mapped_column(Geography(geometry_type="POINT", srid=4326))

    __table_args__ = (Index("ix_verification_events_issue_created", "issue_id", "created_at"),)


class ExternalSubmission(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "external_submissions"

    issue_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("issues.id", ondelete="CASCADE"), nullable=False, index=True
    )
    channel: Mapped[str] = mapped_column(String(48), nullable=False)
    status: Mapped[ExternalSubmissionStatus] = enum_column(
        ExternalSubmissionStatus,
        "external_submission_status",
        nullable=False,
        default=ExternalSubmissionStatus.NOT_SUBMITTED,
        server_default=ExternalSubmissionStatus.NOT_SUBMITTED.value,
        index=True,
    )
    external_reference: Mapped[str | None] = mapped_column(String(200))
    payload: Mapped[dict] = jsonb_column()
    error_message: Mapped[str | None] = mapped_column(Text)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        Index("ix_external_submissions_issue_channel", "issue_id", "channel"),
    )
