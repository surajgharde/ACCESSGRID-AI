"""Enumerations shared by models, schemas and services."""

from __future__ import annotations

from enum import StrEnum


class RoleCode(StrEnum):
    CITIZEN = "CITIZEN"
    MUNICIPAL_OFFICER = "MUNICIPAL_OFFICER"
    MUNICIPAL_ADMIN = "MUNICIPAL_ADMIN"
    PLATFORM_ADMIN = "PLATFORM_ADMIN"


class MobilityType(StrEnum):
    GENERAL = "GENERAL"
    WHEELCHAIR = "WHEELCHAIR"
    ELDERLY = "ELDERLY"
    STROLLER = "STROLLER"


class ReportStatus(StrEnum):
    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    AI_PROCESSING = "AI_PROCESSING"
    AI_FAILED = "AI_FAILED"
    PENDING_CITIZEN_CONFIRMATION = "PENDING_CITIZEN_CONFIRMATION"
    PENDING_REVIEW = "PENDING_REVIEW"
    CONSOLIDATED = "CONSOLIDATED"
    REJECTED = "REJECTED"


class MediaType(StrEnum):
    IMAGE = "IMAGE"
    VIDEO = "VIDEO"
    AUDIO = "AUDIO"


class PublicMediaStatus(StrEnum):
    PRIVATE = "PRIVATE"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class RedactionStatus(StrEnum):
    NOT_REQUIRED = "NOT_REQUIRED"
    APPLIED = "APPLIED"
    UNCERTAIN = "UNCERTAIN"
    REJECTED = "REJECTED"


class AnalysisStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"


class AIMode(StrEnum):
    REAL = "real"
    TEST = "test"
    DEMO = "demo"
    DISABLED = "disabled"


class Severity(StrEnum):
    UNKNOWN = "UNKNOWN"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class IssueStatus(StrEnum):
    SUBMITTED = "SUBMITTED"
    AI_PROCESSING = "AI_PROCESSING"
    PENDING_CITIZEN_CONFIRMATION = "PENDING_CITIZEN_CONFIRMATION"
    PENDING_REVIEW = "PENDING_REVIEW"
    PUBLISHED = "PUBLISHED"
    ASSIGNED = "ASSIGNED"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    IN_PROGRESS = "IN_PROGRESS"
    RESOLUTION_SUBMITTED = "RESOLUTION_SUBMITTED"
    VERIFICATION_PENDING = "VERIFICATION_PENDING"
    RESOLVED = "RESOLVED"
    REOPENED = "REOPENED"
    REJECTED = "REJECTED"
    DUPLICATE = "DUPLICATE"


class IssueCategory(StrEnum):
    ROAD = "ROAD"
    PEDESTRIAN = "PEDESTRIAN"
    SANITATION = "SANITATION"
    WATER_AND_DRAINAGE = "WATER_AND_DRAINAGE"
    PUBLIC_INFRASTRUCTURE = "PUBLIC_INFRASTRUCTURE"
    OTHER = "OTHER"


class LinkType(StrEnum):
    PRIMARY = "PRIMARY"
    DUPLICATE = "DUPLICATE"
    EVIDENCE = "EVIDENCE"
    MANUAL = "MANUAL"


class AssignmentStatus(StrEnum):
    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


class VerificationType(StrEnum):
    AI_COMPARISON = "AI_COMPARISON"
    HUMAN_VERIFICATION = "HUMAN_VERIFICATION"
    CITIZEN_CONFIRMATION = "CITIZEN_CONFIRMATION"
    OFFICER_COMPLETION = "OFFICER_COMPLETION"


class VerificationOutcome(StrEnum):
    PENDING = "PENDING"
    VERIFIED_RESOLVED = "VERIFIED_RESOLVED"
    PARTIALLY_RESOLVED = "PARTIALLY_RESOLVED"
    NOT_RESOLVED = "NOT_RESOLVED"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


class ExternalSubmissionStatus(StrEnum):
    NOT_SUBMITTED = "NOT_SUBMITTED"
    READY_FOR_SUBMISSION = "READY_FOR_SUBMISSION"
    SUBMITTED = "SUBMITTED"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    FAILED = "FAILED"


class DestinationType(StrEnum):
    HOSPITAL = "HOSPITAL"
    SCHOOL = "SCHOOL"
    BUS_STOP = "BUS_STOP"
    METRO_STATION = "METRO_STATION"
    PHARMACY = "PHARMACY"
    GOVERNMENT_OFFICE = "GOVERNMENT_OFFICE"
    PARK = "PARK"
    OTHER = "OTHER"


class EdgeCondition(StrEnum):
    GOOD = "GOOD"
    FAIR = "FAIR"
    POOR = "POOR"
    IMPASSABLE = "IMPASSABLE"
    UNKNOWN = "UNKNOWN"


class EdgeVerification(StrEnum):
    VERIFIED = "VERIFIED"
    UNVERIFIED = "UNVERIFIED"
    DISPUTED = "DISPUTED"


class NodeType(StrEnum):
    JUNCTION = "JUNCTION"
    DESTINATION = "DESTINATION"
    ACCESS_POINT = "ACCESS_POINT"
    OTHER = "OTHER"


class EdgeIssueMatchStatus(StrEnum):
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    REJECTED = "REJECTED"


class SimulationStatus(StrEnum):
    PENDING = "PENDING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class RepairPlanStatus(StrEnum):
    DRAFT = "DRAFT"
    APPROVED = "APPROVED"
    ARCHIVED = "ARCHIVED"


class CostSource(StrEnum):
    OFFICER_ESTIMATE = "OFFICER_ESTIMATE"
    CITIZEN_ESTIMATE = "CITIZEN_ESTIMATE"
    DEMO = "DEMO"
    CONTRACTOR_QUOTE = "CONTRACTOR_QUOTE"


class KnowledgeProvenance(StrEnum):
    OFFICIAL = "OFFICIAL"
    VERIFIED = "VERIFIED"
    SYNTHETIC_DEMO = "SYNTHETIC_DEMO"


class NotificationType(StrEnum):
    AI_ANALYSIS_COMPLETE = "AI_ANALYSIS_COMPLETE"
    REPORT_APPROVED = "REPORT_APPROVED"
    REPORT_REJECTED = "REPORT_REJECTED"
    DUPLICATE_LINKED = "DUPLICATE_LINKED"
    ISSUE_ASSIGNED = "ISSUE_ASSIGNED"
    ISSUE_STATUS_UPDATED = "ISSUE_STATUS_UPDATED"
    COMPLETION_EVIDENCE_SUBMITTED = "COMPLETION_EVIDENCE_SUBMITTED"
    REPAIR_VERIFIED = "REPAIR_VERIFIED"
    ISSUE_REOPENED = "ISSUE_REOPENED"


class BackgroundJobStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    DEAD = "DEAD"


class GovernmentChannel(StrEnum):
    INTERNAL_PORTAL = "INTERNAL_PORTAL"
    COMPLAINT_DOCUMENT = "COMPLAINT_DOCUMENT"
    EXTERNAL_CHANNEL = "EXTERNAL_CHANNEL"


class PriorityAction(StrEnum):
    IMMEDIATE_INSPECTION = "IMMEDIATE_INSPECTION"
    SCHEDULE_INSPECTION = "SCHEDULE_INSPECTION"
    ROUTINE_REVIEW = "ROUTINE_REVIEW"
    GATHER_MORE_EVIDENCE = "GATHER_MORE_EVIDENCE"
    MANUAL_CLASSIFICATION = "MANUAL_CLASSIFICATION"


ISSUE_CATEGORIES: dict[str, list[str]] = {
    "ROAD": ["pothole", "damaged_road", "road_obstruction"],
    "PEDESTRIAN": [
        "broken_footpath",
        "missing_footpath",
        "missing_ramp",
        "blocked_crossing",
        "damaged_tactile_paving",
    ],
    "SANITATION": ["garbage_accumulation", "overflowing_bin"],
    "WATER_AND_DRAINAGE": ["waterlogging", "blocked_drain", "water_leakage"],
    "PUBLIC_INFRASTRUCTURE": [
        "broken_streetlight",
        "damaged_bus_stop",
        "damaged_public_property",
    ],
    "OTHER": ["requires_manual_classification"],
}

CATEGORY_TO_SUBCATEGORIES = ISSUE_CATEGORIES
ALL_CATEGORIES = list(ISSUE_CATEGORIES.keys())


def validate_taxonomy(category: str | None, subcategory: str | None) -> bool:
    if not category or category not in ISSUE_CATEGORIES:
        return False
    if subcategory is None:
        return True
    return subcategory in ISSUE_CATEGORIES[category]
