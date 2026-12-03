"""CSRF protection middleware (signed double-submit + session binding)."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.config import get_settings
from app.core.errors import _error_payload
from app.core.logging import request_id_ctx
from app.core.security import csrf_token_digest, token_hash, verify_signed_csrf
from app.db.session import get_session_factory
from app.models.identity import Session as UserSession

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
CSRF_EXEMPT_PATHS = {
    # Public, side-effect-free computations. They do not modify user-owned
    # resources; internal route snapshots are server-side analytics only.
    "/api/v1/routes/plan",
    "/api/v1/routes/alternatives",
}


class CSRFMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        settings = get_settings()
        path = request.url.path
        if (
            request.method in UNSAFE_METHODS
            and path.startswith(settings.api_v1_prefix)
            and path not in CSRF_EXEMPT_PATHS
        ):
            cookie_token = request.cookies.get(settings.csrf_cookie_name)
            header_token = request.headers.get(settings.csrf_header_name)
            check = verify_signed_csrf(settings, cookie_token or header_token)
            if not check.valid:
                return JSONResponse(
                    status_code=403,
                    content=_error_payload(
                        "CSRF_FAILED",
                        "A valid CSRF token is required for this operation",
                        {"reason": check.reason},
                        request_id_ctx.get(),
                    ),
                )
            if not header_token or not cookie_token or header_token != cookie_token:
                return JSONResponse(
                    status_code=403,
                    content=_error_payload(
                        "CSRF_FAILED",
                        "CSRF header must match the signed CSRF cookie",
                        None,
                        request_id_ctx.get(),
                    ),
                )
            session_token = request.cookies.get(settings.session_cookie_name)
            # Login/register require double-submit, but are not bound to an old session.
            if session_token and path not in {
                f"{settings.api_v1_prefix}/auth/login",
                f"{settings.api_v1_prefix}/auth/register",
            }:
                factory = get_session_factory()
                async with factory() as db:
                    result = await db.execute(
                        select(UserSession).where(
                            UserSession.token_hash == token_hash(session_token),
                            UserSession.revoked_at.is_(None),
                        )
                    )
                    session = result.scalar_one_or_none()
                    if (
                        session is not None
                        and session.expires_at > datetime.now(timezone.utc)
                        and session.csrf_token_hash
                        != csrf_token_digest(settings, cookie_token)
                    ):
                        return JSONResponse(
                            status_code=403,
                            content=_error_payload(
                                "CSRF_FAILED",
                                "CSRF token is not bound to the current session",
                                None,
                                request_id_ctx.get(),
                            ),
                        )
        return await call_next(request)
