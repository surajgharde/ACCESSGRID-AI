"""Validated issue lifecycle state machine.

The lifecycle is intentionally explicit: every status change goes through
`assert_transition` and is recorded in issue_status_history. System-only
transitions are never exposed to user roles.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.core.errors import ForbiddenError, ValidationError
from app.models.enums import IssueStatus, RoleCode

SYSTEM = "SYSTEM"


@dataclass(frozen=True)
class TransitionRule:
    allowed_roles: frozenset[str]
    reason_required: bool = False
    description: str = ""


STAFF_ADMINS = frozenset({RoleCode.MUNICIPAL_ADMIN.value, RoleCode.PLATFORM_ADMIN.value})
OFFICER = frozenset({RoleCode.MUNICIPAL_OFFICER.value})
ADMINS_AND_OFFICER = frozenset(STAFF_ADMINS | OFFICER)
AUTHENTICATED = frozenset(
    {
        RoleCode.CITIZEN.value,
        RoleCode.MUNICIPAL_OFFICER.value,
        RoleCode.MUNICIPAL_ADMIN.value,
        RoleCode.PLATFORM_ADMIN.value,
    }
)
SYSTEM_ONLY = frozenset({SYSTEM})


LIFECYCLE_RULES: dict[tuple[IssueStatus, IssueStatus], TransitionRule] = {
    (IssueStatus.SUBMITTED, IssueStatus.AI_PROCESSING): TransitionRule(
        SYSTEM_ONLY, description="AI analysis started"
    ),
    (IssueStatus.AI_PROCESSING, IssueStatus.PENDING_CITIZEN_CONFIRMATION): TransitionRule(
        SYSTEM_ONLY, description="AI draft ready for citizen confirmation"
    ),
    (IssueStatus.AI_PROCESSING, IssueStatus.PENDING_REVIEW): TransitionRule(
        SYSTEM_ONLY, description="AI draft routed to human review"
    ),
    (IssueStatus.AI_PROCESSING, IssueStatus.REJECTED): TransitionRule(
        SYSTEM_ONLY, reason_required=True, description="AI analysis failed or flagged"
    ),
    (
        IssueStatus.PENDING_CITIZEN_CONFIRMATION,
        IssueStatus.PENDING_REVIEW,
    ): TransitionRule(
        frozenset({RoleCode.CITIZEN.value, SYSTEM}),
        description="Citizen confirmed the AI-assisted draft",
    ),
    (
        IssueStatus.PENDING_CITIZEN_CONFIRMATION,
        IssueStatus.REJECTED,
    ): TransitionRule(
        frozenset({RoleCode.CITIZEN.value}),
        reason_required=True,
        description="Citizen withdrew the report",
    ),
    (IssueStatus.PENDING_REVIEW, IssueStatus.PUBLISHED): TransitionRule(
        STAFF_ADMINS, description="Moderation approved publication"
    ),
    (IssueStatus.PENDING_REVIEW, IssueStatus.REJECTED): TransitionRule(
        STAFF_ADMINS, reason_required=True, description="Moderation rejected"
    ),
    (IssueStatus.PENDING_REVIEW, IssueStatus.DUPLICATE): TransitionRule(
        STAFF_ADMINS, reason_required=True, description="Moderation marked duplicate"
    ),
    (IssueStatus.PUBLISHED, IssueStatus.ASSIGNED): TransitionRule(
        STAFF_ADMINS, description="Issue assigned to an officer"
    ),
    (IssueStatus.PUBLISHED, IssueStatus.DUPLICATE): TransitionRule(
        STAFF_ADMINS, reason_required=True, description="Duplicate consolidation"
    ),
    (IssueStatus.PUBLISHED, IssueStatus.REJECTED): TransitionRule(
        STAFF_ADMINS, reason_required=True
    ),
    (IssueStatus.ASSIGNED, IssueStatus.ACKNOWLEDGED): TransitionRule(
        OFFICER, description="Assigned officer acknowledged the issue"
    ),
    (IssueStatus.ASSIGNED, IssueStatus.PUBLISHED): TransitionRule(
        frozenset(STAFF_ADMINS | OFFICER),
        reason_required=True,
        description="Assignment rejected or cancelled; issue returns to pool",
    ),
    (IssueStatus.ACKNOWLEDGED, IssueStatus.IN_PROGRESS): TransitionRule(
        OFFICER, description="Work started"
    ),
    (IssueStatus.ACKNOWLEDGED, IssueStatus.PUBLISHED): TransitionRule(
        STAFF_ADMINS, reason_required=True, description="Assignment withdrawn"
    ),
    (IssueStatus.IN_PROGRESS, IssueStatus.RESOLUTION_SUBMITTED): TransitionRule(
        OFFICER, description="Officer submitted completion evidence"
    ),
    (IssueStatus.IN_PROGRESS, IssueStatus.REOPENED): TransitionRule(
        STAFF_ADMINS, reason_required=True, description="Issue escalated/reopened"
    ),
    (IssueStatus.RESOLUTION_SUBMITTED, IssueStatus.VERIFICATION_PENDING): TransitionRule(
        frozenset(OFFICER | {SYSTEM}), description="Completion evidence entered verification"
    ),
    (IssueStatus.RESOLUTION_SUBMITTED, IssueStatus.IN_PROGRESS): TransitionRule(
        OFFICER, reason_required=True, description="Completion evidence withdrawn"
    ),
    (IssueStatus.VERIFICATION_PENDING, IssueStatus.RESOLVED): TransitionRule(
        STAFF_ADMINS, reason_required=True, description="Human verification confirmed resolution"
    ),
    (IssueStatus.VERIFICATION_PENDING, IssueStatus.IN_PROGRESS): TransitionRule(
        STAFF_ADMINS, reason_required=True, description="Partial resolution; more work required"
    ),
    (IssueStatus.VERIFICATION_PENDING, IssueStatus.REOPENED): TransitionRule(
        STAFF_ADMINS, reason_required=True, description="Verification found the issue unresolved"
    ),
    (IssueStatus.RESOLVED, IssueStatus.REOPENED): TransitionRule(
        frozenset(AUTHENTICATED | {SYSTEM}),
        reason_required=True,
        description="Issue reopened after resolution",
    ),
    (IssueStatus.REOPENED, IssueStatus.ASSIGNED): TransitionRule(
        STAFF_ADMINS, description="Reopened issue reassigned"
    ),
    (IssueStatus.REOPENED, IssueStatus.PUBLISHED): TransitionRule(
        STAFF_ADMINS, description="Reopened issue returned to pool"
    ),
    (IssueStatus.REOPENED, IssueStatus.IN_PROGRESS): TransitionRule(
        OFFICER, description="Officer resumed work on reopened issue"
    ),
}

ACTIVE_WORK_STATUSES = frozenset(
    {
        IssueStatus.PUBLISHED,
        IssueStatus.ASSIGNED,
        IssueStatus.ACKNOWLEDGED,
        IssueStatus.IN_PROGRESS,
        IssueStatus.RESOLUTION_SUBMITTED,
        IssueStatus.VERIFICATION_PENDING,
        IssueStatus.REOPENED,
    }
)

PUBLIC_STATUSES = frozenset(
    {*ACTIVE_WORK_STATUSES, IssueStatus.RESOLVED, IssueStatus.DUPLICATE}
)

REPORT_TRANSITIONS: dict[tuple[str, str], frozenset[str]] = {
    ("DRAFT", "SUBMITTED"): frozenset({RoleCode.CITIZEN.value}),
    ("SUBMITTED", "AI_PROCESSING"): frozenset({SYSTEM}),
    ("AI_PROCESSING", "PENDING_CITIZEN_CONFIRMATION"): frozenset({SYSTEM}),
    ("AI_PROCESSING", "AI_FAILED"): frozenset({SYSTEM}),
    ("AI_PROCESSING", "PENDING_REVIEW"): frozenset({SYSTEM}),
    ("AI_FAILED", "AI_PROCESSING"): frozenset({RoleCode.CITIZEN.value, SYSTEM}),
    ("AI_FAILED", "PENDING_REVIEW"): frozenset({SYSTEM}),
    ("PENDING_CITIZEN_CONFIRMATION", "PENDING_REVIEW"): frozenset({"CITIZEN", SYSTEM}),
    ("PENDING_CITIZEN_CONFIRMATION", "AI_FAILED"): frozenset({SYSTEM}),
    ("PENDING_REVIEW", "CONSOLIDATED"): frozenset(STAFF_ADMINS),
    ("PENDING_REVIEW", "REJECTED"): frozenset(STAFF_ADMINS),
    ("CONSOLIDATED", "REJECTED"): frozenset(STAFF_ADMINS),
    ("PENDING_CITIZEN_CONFIRMATION", "REJECTED"): frozenset({"CITIZEN"}),
}


def assert_transition(
    current: IssueStatus | str,
    target: IssueStatus | str,
    actor_roles: set[str] | frozenset[str],
    *,
    reason: str | None = None,
    is_system: bool = False,
) -> TransitionRule:
    current_enum = IssueStatus(current)
    target_enum = IssueStatus(target)
    rule = LIFECYCLE_RULES.get((current_enum, target_enum))
    if rule is None:
        raise ValidationError(
            f"Invalid lifecycle transition: {current_enum.value} -> {target_enum.value}",
            code="INVALID_STATUS_TRANSITION",
        )
    roles = set(actor_roles)
    if is_system:
        roles.add(SYSTEM)
    if not (roles & rule.allowed_roles):
        raise ForbiddenError(
            f"Role is not allowed to transition {current_enum.value} -> {target_enum.value}",
            code="STATUS_TRANSITION_FORBIDDEN",
        )
    if rule.reason_required and not (reason and reason.strip()):
        raise ValidationError(
            "A reason is required for this status transition",
            code="TRANSITION_REASON_REQUIRED",
        )
    return rule


def allowed_next_statuses(current: IssueStatus | str, actor_roles: set[str]) -> list[str]:
    current_enum = IssueStatus(current)
    result: list[str] = []
    for (src, dst), rule in LIFECYCLE_RULES.items():
        if src != current_enum:
            continue
        if set(actor_roles) & rule.allowed_roles:
            result.append(dst.value)
    return sorted(result)
