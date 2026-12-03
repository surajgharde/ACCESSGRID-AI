"""Department routing from verified, jurisdiction-specific rules."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import case, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.government import Department, DepartmentIssueRule


@dataclass
class RoutingResolution:
    department_id: uuid.UUID | None
    department_name: str | None
    rule_id: uuid.UUID | None
    manual_review_required: bool
    reason: str


async def resolve_department(
    db: AsyncSession,
    *,
    city_id: uuid.UUID,
    jurisdiction_id: uuid.UUID | None,
    category: str,
    subcategory: str | None,
) -> RoutingResolution:
    stmt = (
        select(DepartmentIssueRule, Department)
        .join(Department, Department.id == DepartmentIssueRule.department_id)
        .where(
            DepartmentIssueRule.city_id == city_id,
            DepartmentIssueRule.category == category,
            DepartmentIssueRule.is_active.is_(True),
            Department.is_active.is_(True),
            or_(
                DepartmentIssueRule.jurisdiction_id.is_(None),
                DepartmentIssueRule.jurisdiction_id == jurisdiction_id,
            ),
            or_(
                DepartmentIssueRule.subcategory.is_(None),
                DepartmentIssueRule.subcategory == subcategory,
            ),
        )
        .order_by(
            case(
                (DepartmentIssueRule.jurisdiction_id.is_not(None), 0),
                else_=1,
            ),
            case((DepartmentIssueRule.subcategory.is_not(None), 0), else_=1),
            DepartmentIssueRule.priority.asc(),
        )
        .limit(1)
    )
    row = (await db.execute(stmt)).first()
    if row is None:
        return RoutingResolution(
            department_id=None,
            department_name=None,
            rule_id=None,
            manual_review_required=True,
            reason="No verified jurisdiction-specific routing rule matches this category",
        )
    rule, department = row
    specificity = "jurisdiction + subcategory" if rule.jurisdiction_id else "city-wide"
    return RoutingResolution(
        department_id=department.id,
        department_name=department.name,
        rule_id=rule.id,
        manual_review_required=False,
        reason=f"Matched active {specificity} rule",
    )
