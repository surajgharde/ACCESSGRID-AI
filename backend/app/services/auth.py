"""Authentication, provisioning and session services."""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.errors import ConflictError, ForbiddenError, NotFoundError, UnauthorizedError
from app.core.security import (
    csrf_token_digest,
    hash_ip,
    hash_password,
    new_opaque_token,
    token_hash,
    validate_password_policy,
    verify_password,
)
from app.models.enums import MobilityType, RoleCode
from app.models.government import Department, Officer
from app.models.identity import LoginAttempt, MobilityProfile, Role, Session, User, UserRole
from app.schemas.auth import CreateOfficerRequest, LoginRequest, RegisterRequest
from app.services.audit import record_audit

ROLE_SEEDS = {
    RoleCode.CITIZEN: ("Citizen", "Citizen who reports and follows civic issues"),
    RoleCode.MUNICIPAL_OFFICER: ("Municipal Officer", "Municipal field officer"),
    RoleCode.MUNICIPAL_ADMIN: ("Municipal Admin", "Municipal authority administrator"),
    RoleCode.PLATFORM_ADMIN: ("Platform Admin", "Platform operator and moderator"),
}


async def bootstrap_roles(db: AsyncSession) -> None:
    existing = {
        row[0] for row in (await db.execute(select(Role.code))).all()
    }
    created = False
    for code, (name, description) in ROLE_SEEDS.items():
        if code.value not in existing:
            db.add(Role(code=code.value, name=name, description=description))
            created = True
    if created:
        await db.commit()


async def _role(db: AsyncSession, code: RoleCode) -> Role:
    result = await db.execute(select(Role).where(Role.code == code.value))
    role = result.scalar_one_or_none()
    if role is None:
        raise NotFoundError(f"Role {code.value} is not provisioned")
    return role


async def roles_for_user(db: AsyncSession, user_id: uuid.UUID) -> list[str]:
    result = await db.execute(
        select(Role.code).join(UserRole, UserRole.role_id == Role.id).where(UserRole.user_id == user_id)
    )
    return [row[0] for row in result.all()]


async def get_user_by_email(db: AsyncSession, email: str) -> User | None:
    result = await db.execute(select(User).where(User.email == email.strip().lower()))
    return result.scalar_one_or_none()


async def create_session(
    db: AsyncSession,
    *,
    user: User,
    signed_csrf_token: str,
    settings: Settings | None = None,
    user_agent: str | None = None,
    ip_hash: str | None = None,
) -> tuple[Session, str]:
    settings = settings or get_settings()
    now = datetime.now(timezone.utc)
    raw_token = new_opaque_token(32)
    session = Session(
        user_id=user.id,
        token_hash=token_hash(raw_token),
        csrf_token_hash=csrf_token_digest(settings, signed_csrf_token),
        user_agent=(user_agent or "")[:512] or None,
        ip_hash=ip_hash,
        expires_at=now + timedelta(hours=settings.session_ttl_hours),
        last_seen_at=now,
    )
    db.add(session)
    return session, raw_token


async def register_citizen(
    db: AsyncSession,
    payload: RegisterRequest,
    *,
    signed_csrf_token: str,
    user_agent: str | None,
    ip_hash: str | None,
    request_id: str | None,
) -> tuple[User, list[str], Session, str]:
    settings = get_settings()
    validate_password_policy(payload.password, settings.password_min_length)
    email = payload.email.strip().lower()
    existing = await get_user_by_email(db, email)
    if existing is not None:
        raise ConflictError("An account with this email already exists", code="EMAIL_IN_USE")
    citizen_role = await _role(db, RoleCode.CITIZEN)
    user = User(
        email=email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name,
        phone=payload.phone,
        is_active=True,
        is_demo=False,
    )
    db.add(user)
    await db.flush()
    db.add(UserRole(user_id=user.id, role_id=citizen_role.id))
    if payload.mobility_profile:
        db.add(
            MobilityProfile(
                user_id=user.id,
                profile_type=payload.mobility_profile,
                is_default=True,
                preferences={},
            )
        )
    db.add(
        LoginAttempt(
            email_hash=hashlib.sha256(email.encode()).hexdigest(),
            ip_hash=ip_hash,
            successful=True,
            reason="registered",
        )
    )
    await record_audit(
        db,
        action="USER_REGISTERED",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        after={"email": email, "role": RoleCode.CITIZEN.value},
        request_id=request_id,
        ip_hash=ip_hash,
    )
    session, raw_token = await create_session(
        db,
        user=user,
        signed_csrf_token=signed_csrf_token,
        settings=settings,
        user_agent=user_agent,
        ip_hash=ip_hash,
    )
    await db.commit()
    return user, [RoleCode.CITIZEN.value], session, raw_token


def _dummy_verify(password: str) -> None:
    # Equalises the observable cost of unknown-user logins.
    try:
        verify_password(password, "$argon2id$v=19$m=65536,t=3,p=2$c29tZXNhbHRzb21lc2FsdA$Zm9vYmFyYmF6cXV4Zm9vYmFyYmF6cXV4Zm9vYmFyYmE")
    except Exception:
        pass


async def authenticate_user(
    db: AsyncSession,
    payload: LoginRequest,
    *,
    signed_csrf_token: str,
    user_agent: str | None,
    ip_hash: str | None,
    request_id: str | None,
) -> tuple[User, list[str], Session, str]:
    settings = get_settings()
    email = payload.email.strip().lower()
    user = await get_user_by_email(db, email)
    email_hash = hashlib.sha256(email.encode()).hexdigest()
    if user is None:
        _dummy_verify(payload.password)
        db.add(
            LoginAttempt(
                email_hash=email_hash,
                ip_hash=ip_hash,
                successful=False,
                reason="unknown_user",
            )
        )
        await db.commit()
        raise UnauthorizedError("Invalid email or password", code="INVALID_CREDENTIALS")
    if not user.is_active:
        db.add(
            LoginAttempt(
                email_hash=email_hash,
                ip_hash=ip_hash,
                successful=False,
                reason="inactive_user",
            )
        )
        await db.commit()
        raise ForbiddenError("This account is not active", code="ACCOUNT_INACTIVE")
    if not verify_password(payload.password, user.password_hash):
        db.add(
            LoginAttempt(
                email_hash=email_hash,
                ip_hash=ip_hash,
                successful=False,
                reason="bad_password",
            )
        )
        await db.commit()
        raise UnauthorizedError("Invalid email or password", code="INVALID_CREDENTIALS")
    user.last_login_at = datetime.now(timezone.utc)
    db.add(
        LoginAttempt(
            email_hash=email_hash,
            ip_hash=ip_hash,
            successful=True,
            reason="password_login",
        )
    )
    roles = await roles_for_user(db, user.id)
    session, raw_token = await create_session(
        db,
        user=user,
        signed_csrf_token=signed_csrf_token,
        settings=settings,
        user_agent=user_agent,
        ip_hash=ip_hash,
    )
    await record_audit(
        db,
        action="USER_LOGIN",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        request_id=request_id,
        ip_hash=ip_hash,
    )
    await db.commit()
    return user, roles, session, raw_token


async def revoke_session(
    db: AsyncSession,
    session: Session,
    *,
    actor_id: uuid.UUID,
    request_id: str | None,
    ip_hash: str | None,
) -> None:
    session.revoked_at = datetime.now(timezone.utc)
    await record_audit(
        db,
        action="USER_LOGOUT",
        entity_type="session",
        entity_id=session.id,
        actor_user_id=actor_id,
        request_id=request_id,
        ip_hash=ip_hash,
    )
    await db.commit()


async def provision_officer(
    db: AsyncSession,
    payload: CreateOfficerRequest,
    *,
    admin_role: str,
    admin_user_id: uuid.UUID,
    admin_city_id: uuid.UUID | None,
    request_id: str | None,
    ip_hash: str | None,
) -> tuple[User, Officer, list[str]]:
    settings = get_settings()
    validate_password_policy(payload.temporary_password, settings.password_min_length)
    email = payload.email.strip().lower()
    if await get_user_by_email(db, email):
        raise ConflictError("An account with this email already exists", code="EMAIL_IN_USE")
    dept_result = await db.execute(select(Department).where(Department.id == payload.department_id))
    department = dept_result.scalar_one_or_none()
    if department is None:
        raise NotFoundError("Department not found")
    is_platform_admin = admin_role == RoleCode.PLATFORM_ADMIN.value
    if not is_platform_admin:
        if admin_city_id is None or department.city_id != admin_city_id:
            raise ForbiddenError("Department is outside your jurisdiction")
        if payload.role != RoleCode.MUNICIPAL_OFFICER:
            raise ForbiddenError("Municipal admins can only provision officers")
    selected_role = await _role(db, payload.role)
    user = User(
        email=email,
        password_hash=hash_password(payload.temporary_password),
        full_name=payload.full_name.strip(),
        is_active=True,
        is_demo=False,
    )
    db.add(user)
    await db.flush()
    db.add(UserRole(user_id=user.id, role_id=selected_role.id, granted_by=admin_user_id))
    officer = Officer(
        user_id=user.id,
        department_id=payload.department_id,
        jurisdiction_id=payload.jurisdiction_id,
        employee_code=payload.employee_code,
        designation=payload.designation,
        is_active=True,
    )
    db.add(officer)
    await record_audit(
        db,
        action="OFFICER_PROVISIONED",
        entity_type="officer",
        entity_id=officer.id,
        actor_user_id=admin_user_id,
        after={
            "email": email,
            "role": payload.role.value,
            "department_id": str(payload.department_id),
            "jurisdiction_id": str(payload.jurisdiction_id) if payload.jurisdiction_id else None,
        },
        request_id=request_id,
        ip_hash=ip_hash,
    )
    await db.commit()
    return user, officer, [payload.role.value]


async def set_mobility_profile(
    db: AsyncSession,
    user_id: uuid.UUID,
    profile_type: MobilityType,
    preferences: dict,
) -> MobilityProfile:
    result = await db.execute(
        select(MobilityProfile).where(
            MobilityProfile.user_id == user_id, MobilityProfile.profile_type == profile_type
        )
    )
    profile = result.scalar_one_or_none()
    if profile is None:
        profile = MobilityProfile(
            user_id=user_id, profile_type=profile_type, preferences=preferences
        )
        db.add(profile)
    else:
        profile.preferences = preferences
    await db.commit()
    return profile
