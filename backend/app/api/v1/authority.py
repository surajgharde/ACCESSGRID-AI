"""Municipal authority endpoints (base workflows; extended in later stages)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import (
    Principal,
    get_current_principal,
    request_ip_hash,
    require_admin,
    require_staff,
)
from app.core.errors import ForbiddenError, NotFoundError
from app.core.lifecycle import allowed_next_statuses
from app.db.session import get_db
from app.models.enums import AssignmentStatus, IssueCategory, IssueStatus, Severity
from app.models.government import Department, Officer
from app.models.identity import User
from app.models.reporting import Issue, IssueAssignment
from app.schemas.auth import OfficerOut
from app.schemas.authority import (
    AssignIssueRequest,
    AssignmentDecisionRequest,
    AssignmentOut,
    IssueCommentCreate,
    IssueTransitionRequest,
    LinkReportRequest,
)
from app.schemas.common import Page
from app.schemas.issues import AuthorityIssueDetailOut, AuthorityIssueOut
from app.services import issues as issue_service

router = APIRouter(prefix="/authority", tags=["municipal authority"])


@router.get("/issues", response_model=Page[AuthorityIssueOut])
async def list_authority_issues(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status_filter: IssueStatus | None = Query(None, alias="status"),
    category: IssueCategory | None = None,
    severity: Severity | None = None,
    department_id: uuid.UUID | None = None,
    ward_id: uuid.UUID | None = None,
    jurisdiction_id: uuid.UUID | None = None,
    assigned_to_me: bool = False,
    sla_overdue: bool = False,
    search: str | None = Query(None, max_length=120),
    principal: Principal = Depends(require_staff),
    db: AsyncSession = Depends(get_db),
) -> Page[AuthorityIssueOut]:
    items, total = await issue_service.list_authority_issues(
        db,
        principal,
        page=page,
        page_size=page_size,
        status=status_filter.value if status_filter else None,
        category=category.value if category else None,
        severity=severity.value if severity else None,
        department_id=department_id,
        ward_id=ward_id,
        jurisdiction_id=jurisdiction_id,
        assigned_to_me=assigned_to_me,
        sla_overdue=sla_overdue,
        search=search,
    )
    return Page[AuthorityIssueOut].build(items, page, page_size, total)


@router.get("/issues/{issue_id}", response_model=AuthorityIssueDetailOut)
async def get_authority_issue(
    issue_id: uuid.UUID,
    principal: Principal = Depends(require_staff),
    db: AsyncSession = Depends(get_db),
) -> AuthorityIssueDetailOut:
    issue = await issue_service.get_issue_for_authority(db, issue_id, principal)
    result = await issue_service.serialize_authority_issue(db, issue, principal, detail=True)
    assert isinstance(result, AuthorityIssueDetailOut)
    return result


@router.post("/issues/{issue_id}/assign")
async def assign_issue(
    issue_id: uuid.UUID,
    payload: AssignIssueRequest,
    request: Request,
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    issue = await issue_service.get_issue_for_authority(db, issue_id, principal)
    assignment = await issue_service.assign_issue(
        db,
        issue=issue,
        officer_id=payload.officer_id,
        admin=principal,
        reason=payload.reason,
        sla_days=payload.sla_days,
        request_id=getattr(request.state, "request_id", None),
        ip_hash=request_ip_hash(request),
    )
    return {
        "assignment_id": str(assignment.id),
        "issue_id": str(issue_id),
        "status": assignment.status.value,
        "sla_due_at": assignment.sla_due_at.isoformat() if assignment.sla_due_at else None,
        "note": "Internal assignment only. This is not an external government submission.",
    }


@router.get("/assignments/me", response_model=Page[AssignmentOut])
async def my_assignments(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    active_only: bool = True,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> Page[AssignmentOut]:
    if principal.officer is None:
        raise ForbiddenError("No officer profile is associated with this account")
    from sqlalchemy import func

    conditions = [IssueAssignment.officer_id == principal.officer.id]
    if active_only:
        conditions.append(
            IssueAssignment.status.in_([AssignmentStatus.PENDING, AssignmentStatus.ACCEPTED])
        )
    total = await db.scalar(select(func.count(IssueAssignment.id)).where(*conditions))
    rows = (
        await db.execute(
            select(IssueAssignment, Issue, User)
            .join(Issue, Issue.id == IssueAssignment.issue_id)
            .join(Officer, Officer.id == IssueAssignment.officer_id)
            .join(User, User.id == Officer.user_id)
            .where(*conditions)
            .order_by(IssueAssignment.assigned_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    items = [
        AssignmentOut(
            id=assignment.id,
            issue_id=issue.id,
            issue_public_reference=issue.public_reference,
            issue_title=issue.title,
            officer_id=assignment.officer_id,
            officer_name=user.full_name,
            status=assignment.status.value,
            reason=assignment.reason,
            assigned_at=assignment.assigned_at,
            responded_at=assignment.responded_at,
            sla_due_at=assignment.sla_due_at,
            is_demo=issue.is_demo,
        )
        for assignment, issue, user in rows
    ]
    return Page[AssignmentOut].build(items, page, page_size, int(total or 0))


@router.post("/assignments/{assignment_id}/respond")
async def respond_to_assignment(
    assignment_id: uuid.UUID,
    payload: AssignmentDecisionRequest,
    request: Request,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> dict:
    assignment = await db.get(IssueAssignment, assignment_id)
    if assignment is None:
        raise NotFoundError("Assignment not found")
    updated = await issue_service.respond_to_assignment(
        db,
        assignment=assignment,
        officer_principal=principal,
        accept=payload.accept,
        reason=payload.reason,
        request_id=getattr(request.state, "request_id", None),
        ip_hash=request_ip_hash(request),
    )
    return {"assignment_id": str(updated.id), "status": updated.status.value}


@router.post("/issues/{issue_id}/transition")
async def transition_issue(
    issue_id: uuid.UUID,
    payload: IssueTransitionRequest,
    request: Request,
    principal: Principal = Depends(require_staff),
    db: AsyncSession = Depends(get_db),
) -> dict:
    issue = await issue_service.get_issue_for_authority(db, issue_id, principal)
    updated = await issue_service.transition_issue(
        db,
        issue=issue,
        target=payload.new_status,
        actor=principal,
        reason=payload.reason,
        evidence_media_id=payload.evidence_media_id,
        request_id=getattr(request.state, "request_id", None),
        ip_hash=request_ip_hash(request),
    )
    return {
        "issue_id": str(updated.id),
        "status": updated.status.value,
        "is_public": updated.is_public,
        "allowed_next_statuses": allowed_next_statuses(updated.status, principal.roles),
    }


@router.post("/issues/{issue_id}/comments")
async def add_issue_comment(
    issue_id: uuid.UUID,
    payload: IssueCommentCreate,
    request: Request,
    principal: Principal = Depends(require_staff),
    db: AsyncSession = Depends(get_db),
) -> dict:
    issue = await issue_service.get_issue_for_authority(db, issue_id, principal)
    comment = await issue_service.add_issue_comment(
        db,
        issue=issue,
        author=principal,
        body=payload.body,
        visibility=payload.visibility,
        request_id=getattr(request.state, "request_id", None),
    )
    return {
        "comment_id": str(comment.id),
        "issue_id": str(issue_id),
        "visibility": comment.visibility,
    }


@router.post("/issues/{issue_id}/link-report")
async def link_report(
    issue_id: uuid.UUID,
    payload: LinkReportRequest,
    request: Request,
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    issue = await issue_service.get_issue_for_authority(db, issue_id, principal)
    link = await issue_service.link_report_to_issue(
        db,
        issue=issue,
        report_id=payload.report_id,
        link_type=payload.link_type,
        admin=principal,
        notes=payload.notes,
        request_id=getattr(request.state, "request_id", None),
    )
    return {
        "link_id": str(link.id),
        "issue_id": str(issue_id),
        "report_id": str(payload.report_id),
        "link_type": link.link_type.value,
    }


@router.delete("/issues/{issue_id}/link-report/{report_id}")
async def unlink_report(
    issue_id: uuid.UUID,
    report_id: uuid.UUID,
    request: Request,
    reason: str = Query(min_length=3, max_length=1000),
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    issue = await issue_service.get_issue_for_authority(db, issue_id, principal)
    await issue_service.unlink_report_from_issue(
        db,
        issue=issue,
        report_id=report_id,
        admin=principal,
        reason=reason,
        request_id=getattr(request.state, "request_id", None),
    )
    return {"issue_id": str(issue_id), "report_id": str(report_id), "unlinked": True}


@router.get("/officers", response_model=list[OfficerOut])
async def list_officers(
    department_id: uuid.UUID | None = None,
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[OfficerOut]:
    conditions = [Officer.is_active.is_(True)]
    if department_id:
        conditions.append(Officer.department_id == department_id)
    if not principal.is_platform_admin:
        conditions.append(Department.city_id == principal.city_id)
    rows = (
        await db.execute(
            select(Officer, User, Department)
            .join(User, User.id == Officer.user_id)
            .join(Department, Department.id == Officer.department_id)
            .where(*conditions)
            .order_by(User.full_name)
        )
    ).all()
    return [
        OfficerOut(
            id=officer.id,
            user_id=officer.user_id,
            email=user.email,
            full_name=user.full_name,
            department_id=officer.department_id,
            jurisdiction_id=officer.jurisdiction_id,
            employee_code=officer.employee_code,
            designation=officer.designation,
            is_active=officer.is_active,
            is_demo=officer.is_demo,
        )
        for officer, user, _department in rows
    ]
