"""Authentication and authorization dependencies."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.security import hash_ip, token_hash
from app.db.session import get_db
from app.models.enums import RoleCode
from app.models.government import Department, Officer
from app.models.identity import Role, Session, User, UserRole


@dataclass
class Principal:
    user: User
    roles: set[str]
    session: Session | None = None
    officer: Officer | None = None
    permissions: set[str] = field(default_factory=set)

    @property
    def id(self) -> uuid.UUID:
        return self.user.id

    @property
    def is_demo(self) -> bool:
        return self.user.is_demo

    def has_role(self, *roles: RoleCode | str) -> bool:
        wanted = {r.value if isinstance(r, RoleCode) else r for r in roles}
        return bool(self.roles & wanted)

    @property
    def is_platform_admin(self) -> bool:
        return RoleCode.PLATFORM_ADMIN.value in self.roles

    @property
    def is_municipal_admin(self) -> bool:
        return RoleCode.MUNICIPAL_ADMIN.value in self.roles

    @property
    def is_officer(self) -> bool:
        return RoleCode.MUNICIPAL_OFFICER.value in self.roles

    @property
    def is_staff(self) -> bool:
        return self.is_platform_admin or self.is_municipal_admin or self.is_officer

    @property
    def city_id(self) -> uuid.UUID | None:
        if self.officer and self.officer.department_id:
            # loaded eagerly by dependencies below
            return getattr(self.officer, "_city_id", None) or self._city_id
        return self._city_id

    _city_id: uuid.UUID | None = None

    @property
    def department_id(self) -> uuid.UUID | None:
        return self.officer.department_id if self.officer else None

    @property
    def jurisdiction_id(self) -> uuid.UUID | None:
        return self.officer.jurisdiction_id if self.officer else None


def client_ip(request: Request, settings: Settings) -> str:
    if settings.trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


async def _load_principal(
    request: Request, db: AsyncSession, *, required: bool
) -> Principal | None:
    settings = get_settings()
    raw_token = request.cookies.get(settings.session_cookie_name)
    if not raw_token:
        if required:
            raise UnauthorizedError("Authentication required")
        return None
    result = await db.execute(
        select(Session).where(
            Session.token_hash == token_hash(raw_token),
            Session.revoked_at.is_(None),
        )
    )
    session = result.scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if session is None or session.expires_at <= now:
        if required:
            raise UnauthorizedError("Session expired or invalid")
        return None
    idle_limit = settings.session_idle_timeout_minutes
    if idle_limit > 0 and session.last_seen_at is not None:
        idle_seconds = (now - session.last_seen_at).total_seconds()
        if idle_seconds > idle_limit * 60:
            if required:
                raise UnauthorizedError("Session expired due to inactivity")
            return None

    user_result = await db.execute(select(User).where(User.id == session.user_id))
    user = user_result.scalar_one_or_none()
    if user is None or not user.is_active:
        if required:
            raise UnauthorizedError("User account is not active")
        return None

    role_rows = await db.execute(
        select(Role.code)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == user.id)
    )
    roles = {row[0] for row in role_rows.all()}

    officer_result = await db.execute(
        select(Officer).where(Officer.user_id == user.id, Officer.is_active.is_(True))
    )
    officer = officer_result.scalar_one_or_none()
    principal = Principal(user=user, roles=roles, session=session, officer=officer)
    if officer is not None:
        dept = await db.execute(
            select(Department.city_id).where(Department.id == officer.department_id)
        )
        principal._city_id = dept.scalar_one_or_none()

    # Session activity is refreshed at most once per minute to avoid write
    # amplification. The change is committed by the next mutation normally;
    # it is an optimisation, never a security requirement.
    if (now - session.last_seen_at).total_seconds() > 60:
        session.last_seen_at = now
        if request.method == "GET":
            await db.commit()
    request.state.principal = principal
    return principal


async def get_optional_principal(
    request: Request, db: AsyncSession = Depends(get_db)
) -> Principal | None:
    return await _load_principal(request, db, required=False)


async def get_current_principal(
    request: Request, db: AsyncSession = Depends(get_db)
) -> Principal:
    principal = await _load_principal(request, db, required=True)
    assert principal is not None
    return principal


def require_roles(*roles: RoleCode | str):
    wanted = {r.value if isinstance(r, RoleCode) else r for r in roles}

    async def dependency(
        principal: Principal = Depends(get_current_principal),
    ) -> Principal:
        if not (principal.roles & wanted):
            raise ForbiddenError("Your role is not permitted to perform this action")
        return principal

    return dependency


require_staff = require_roles(
    RoleCode.MUNICIPAL_OFFICER, RoleCode.MUNICIPAL_ADMIN, RoleCode.PLATFORM_ADMIN
)
require_admin = require_roles(RoleCode.MUNICIPAL_ADMIN, RoleCode.PLATFORM_ADMIN)
require_platform_admin = require_roles(RoleCode.PLATFORM_ADMIN)


def ensure_city_scope(principal: Principal, city_id: uuid.UUID) -> None:
    """Enforce jurisdiction-level isolation for municipal users."""
    if principal.is_platform_admin:
        return
    if principal.city_id is None or principal.city_id != city_id:
        raise ForbiddenError("Issue is outside your jurisdiction")


def ensure_department_scope(principal: Principal, department_id: uuid.UUID | None) -> None:
    if principal.is_platform_admin or principal.is_municipal_admin:
        return
    if principal.is_officer and department_id != principal.department_id:
        raise ForbiddenError("Issue belongs to another department")


async def get_current_officer(
    principal: Principal = Depends(get_current_principal),
) -> Principal:
    if principal.officer is None:
        raise ForbiddenError("No active officer profile is associated with this account")
    return principal


def request_ip_hash(request: Request) -> str:
    return hash_ip(client_ip(request, get_settings()), get_settings().secret_key)
