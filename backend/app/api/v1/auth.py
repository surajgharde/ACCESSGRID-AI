"""Authentication API endpoints."""

from __future__ import annotations

import hashlib

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.deps import (
    Principal,
    client_ip,
    get_current_principal,
    get_optional_principal,
    request_ip_hash,
)
from app.core.errors import ForbiddenError, RateLimitError
from app.core.middleware import REQUEST_ID_HEADER
from app.core.rate_limit import rate_limiter
from app.core.security import (
    csrf_token_digest,
    sign_csrf,
    verify_signed_csrf,
)
from app.db.session import get_db
from app.models.enums import MobilityType
from app.models.identity import MobilityProfile
from app.schemas.auth import (
    CsrfTokenOut,
    LoginRequest,
    MeOut,
    MobilityProfileOut,
    RegisterRequest,
    UserOut,
)
from app.schemas.common import MessageResponse
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["authentication"])


def _set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        settings.session_cookie_name,
        token,
        max_age=settings.session_ttl_hours * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
        domain=settings.cookie_domain,
    )


def _set_csrf_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        settings.csrf_cookie_name,
        token,
        max_age=settings.session_ttl_hours * 3600,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
        domain=settings.cookie_domain,
    )


def _clear_auth_cookies(response: Response, settings: Settings) -> None:
    response.delete_cookie(settings.session_cookie_name, path="/", domain=settings.cookie_domain)
    response.delete_cookie(settings.csrf_cookie_name, path="/", domain=settings.cookie_domain)


async def _enforce_auth_rate_limit(request: Request, action: str, email: str) -> None:
    settings = get_settings()
    ip = client_ip(request, settings)
    email_digest = hashlib.sha256(email.strip().lower().encode()).hexdigest()[:16]
    allowed, retry_after = await rate_limiter.check(
        f"auth:{action}:{ip}:{email_digest}",
        limit=settings.auth_rate_limit_per_minute,
        window_seconds=60,
    )
    if not allowed:
        raise RateLimitError(
            "Too many authentication attempts. Try again later.",
            headers={"Retry-After": str(retry_after)},
        )


def _user_out(user, roles: list[str]) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        roles=sorted(roles),
        is_active=user.is_active,
        is_demo=user.is_demo,
        created_at=user.created_at,
    )


@router.get("/csrf", response_model=CsrfTokenOut, summary="Issue a signed CSRF token")
async def issue_csrf(
    request: Request,
    response: Response,
    principal: Principal | None = Depends(get_optional_principal),
    db: AsyncSession = Depends(get_db),
) -> CsrfTokenOut:
    settings = get_settings()
    existing = request.cookies.get(settings.csrf_cookie_name)
    token = existing if existing and verify_signed_csrf(settings, existing).valid else sign_csrf(settings)
    if principal is not None and principal.session is not None:
        digest = csrf_token_digest(settings, token)
        if principal.session.csrf_token_hash != digest:
            principal.session.csrf_token_hash = digest
            await db.commit()
    _set_csrf_cookie(response, token, settings)
    return CsrfTokenOut(csrf_token=token)


@router.post(
    "/register",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    summary="Register a citizen account",
)
async def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> UserOut:
    settings = get_settings()
    await _enforce_auth_rate_limit(request, "register", payload.email)
    csrf_token = request.cookies.get(settings.csrf_cookie_name)
    if not csrf_token:
        raise ForbiddenError("CSRF token is required", code="CSRF_FAILED")
    user, roles, session, raw_token = await auth_service.register_citizen(
        db,
        payload,
        signed_csrf_token=csrf_token,
        user_agent=request.headers.get("user-agent"),
        ip_hash=request_ip_hash(request),
        request_id=getattr(request.state, "request_id", None),
    )
    _set_session_cookie(response, raw_token, settings)
    _set_csrf_cookie(response, csrf_token, settings)
    response.headers[REQUEST_ID_HEADER] = getattr(request.state, "request_id", "")
    return _user_out(user, roles)


@router.post("/login", response_model=UserOut, summary="Sign in with email and password")
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> UserOut:
    settings = get_settings()
    await _enforce_auth_rate_limit(request, "login", payload.email)
    csrf_token = request.cookies.get(settings.csrf_cookie_name)
    if not csrf_token:
        raise ForbiddenError("CSRF token is required", code="CSRF_FAILED")
    user, roles, session, raw_token = await auth_service.authenticate_user(
        db,
        payload,
        signed_csrf_token=csrf_token,
        user_agent=request.headers.get("user-agent"),
        ip_hash=request_ip_hash(request),
        request_id=getattr(request.state, "request_id", None),
    )
    _set_session_cookie(response, raw_token, settings)
    _set_csrf_cookie(response, csrf_token, settings)
    return _user_out(user, roles)


@router.post("/logout", response_model=MessageResponse, summary="Revoke the current session")
async def logout(
    request: Request,
    response: Response,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    if principal.session is not None:
        await auth_service.revoke_session(
            db,
            principal.session,
            actor_id=principal.id,
            request_id=getattr(request.state, "request_id", None),
            ip_hash=request_ip_hash(request),
        )
    _clear_auth_cookies(response, get_settings())
    return MessageResponse(message="Signed out")


@router.get("/me", response_model=MeOut, summary="Current authenticated user")
async def me(
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> MeOut:
    profiles = (
        await db.execute(select(MobilityProfile).where(MobilityProfile.user_id == principal.id))
    ).scalars().all()
    return MeOut(
        id=principal.user.id,
        email=principal.user.email,
        full_name=principal.user.full_name,
        phone=principal.user.phone,
        roles=sorted(principal.roles),
        is_active=principal.user.is_active,
        is_demo=principal.user.is_demo,
        created_at=principal.user.created_at,
        officer_id=principal.officer.id if principal.officer else None,
        department_id=principal.department_id,
        jurisdiction_id=principal.jurisdiction_id,
        city_id=principal.city_id,
        mobility_profiles=[MobilityProfileOut.model_validate(p) for p in profiles],
    )


class MobilityProfileRequest(BaseModel):
    profile_type: MobilityType
    preferences: dict = Field(default_factory=dict)
    is_default: bool = False


@router.put(
    "/mobility-profile",
    response_model=MobilityProfileOut,
    summary="Configure a mobility profile preference",
)
async def upsert_mobility_profile(
    payload: MobilityProfileRequest,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> MobilityProfileOut:
    profile = await auth_service.set_mobility_profile(
        db, principal.id, payload.profile_type, payload.preferences
    )
    if payload.is_default:
        await db.execute(
            update(MobilityProfile)
            .where(MobilityProfile.user_id == principal.id, MobilityProfile.id != profile.id)
            .values(is_default=False)
        )
        profile.is_default = True
        await db.commit()
    return MobilityProfileOut.model_validate(profile)
