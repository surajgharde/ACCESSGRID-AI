"""Platform administration endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Principal, request_ip_hash, require_admin, require_platform_admin
from app.core.errors import NotFoundError
from app.db.session import get_db
from app.models.enums import RoleCode
from app.models.government import Department, Officer
from app.models.identity import Role, User, UserRole
from app.models.operations import AuditLog
from app.schemas.auth import (
    AuditLogOut,
    CreateOfficerRequest,
    OfficerOut,
    UserAdminOut,
)
from app.schemas.common import Page
from app.services import auth as auth_service

router = APIRouter(prefix="/admin", tags=["administration"])


@router.get("/users", response_model=Page[UserAdminOut])
async def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    role: RoleCode | None = None,
    active: bool | None = None,
    search: str | None = Query(None, max_length=120),
    principal: Principal = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> Page[UserAdminOut]:
    conditions = []
    if active is not None:
        conditions.append(User.is_active.is_(active))
    if search:
        pattern = f"%{search.strip()}%"
        conditions.append(or_(User.email.ilike(pattern), User.full_name.ilike(pattern)))
    count_stmt = select(func.count(func.distinct(User.id))).where(*conditions)
    stmt = select(User).where(*conditions)
    if role is not None:
        count_stmt = (
            count_stmt.join(UserRole, UserRole.user_id == User.id)
            .join(Role, Role.id == UserRole.role_id)
            .where(Role.code == role.value)
        )
        stmt = (
            stmt.join(UserRole, UserRole.user_id == User.id)
            .join(Role, Role.id == UserRole.role_id)
            .where(Role.code == role.value)
        )
    total = await db.scalar(count_stmt)
    rows = (
        await db.execute(
            stmt.order_by(User.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    items: list[UserAdminOut] = []
    for user in rows:
        roles = await auth_service.roles_for_user(db, user.id)
        officer = await db.scalar(select(Officer).where(Officer.user_id == user.id))
        items.append(
            UserAdminOut(
                id=user.id,
                email=user.email,
                full_name=user.full_name,
                phone=user.phone,
                roles=sorted(roles),
                is_active=user.is_active,
                is_demo=user.is_demo,
                created_at=user.created_at,
                last_login_at=user.last_login_at,
                department_id=officer.department_id if officer else None,
                jurisdiction_id=officer.jurisdiction_id if officer else None,
            )
        )
    return Page[UserAdminOut].build(items, page, page_size, int(total or 0))


@router.post("/officers", response_model=OfficerOut, status_code=201)
async def create_officer(
    payload: CreateOfficerRequest,
    request: Request,
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> OfficerOut:
    admin_role = (
        RoleCode.PLATFORM_ADMIN.value if principal.is_platform_admin else RoleCode.MUNICIPAL_ADMIN.value
    )
    user, officer, roles = await auth_service.provision_officer(
        db,
        payload,
        admin_role=admin_role,
        admin_user_id=principal.id,
        admin_city_id=principal.city_id,
        request_id=getattr(request.state, "request_id", None),
        ip_hash=request_ip_hash(request),
    )
    return OfficerOut(
        id=officer.id,
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        department_id=officer.department_id,
        jurisdiction_id=officer.jurisdiction_id,
        employee_code=officer.employee_code,
        designation=officer.designation,
        is_active=officer.is_active,
        is_demo=officer.is_demo,
    )


@router.get("/officers", response_model=list[OfficerOut])
async def list_officers(
    principal: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[OfficerOut]:
    conditions = [Officer.is_active.is_(True)]
    if not principal.is_platform_admin:
        conditions.append(Department.city_id == principal.city_id)
    rows = (
        await db.execute(
            select(Officer, User)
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
        for officer, user in rows
    ]


@router.get("/audit-logs", response_model=Page[AuditLogOut])
async def list_audit_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    action: str | None = None,
    entity_type: str | None = None,
    entity_id: str | None = None,
    actor_user_id: uuid.UUID | None = None,
    principal: Principal = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> Page[AuditLogOut]:
    conditions = []
    if action:
        conditions.append(AuditLog.action == action)
    if entity_type:
        conditions.append(AuditLog.entity_type == entity_type)
    if entity_id:
        conditions.append(AuditLog.entity_id == entity_id)
    if actor_user_id:
        conditions.append(AuditLog.actor_user_id == actor_user_id)
    total = await db.scalar(select(func.count(AuditLog.id)).where(*conditions))
    rows = (
        await db.execute(
            select(AuditLog)
            .where(*conditions)
            .order_by(AuditLog.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    return Page[AuditLogOut].build(
        [AuditLogOut.model_validate(entry) for entry in rows],
        page,
        page_size,
        int(total or 0),
    )
