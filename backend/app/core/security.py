"""Security primitives: password hashing, tokens, signed CSRF tokens."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import Settings
from app.core.errors import ValidationError

_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2, hash_len=32, salt_len=16)


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    try:
        return _hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return True


def validate_password_policy(password: str, minimum_length: int = 10) -> None:
    errors: list[str] = []
    if len(password) < minimum_length:
        errors.append(f"Password must be at least {minimum_length} characters")
    if password.lower() == password:
        errors.append("Password must contain an uppercase letter")
    if password.upper() == password:
        errors.append("Password must contain a lowercase letter")
    if not any(ch.isdigit() for ch in password):
        errors.append("Password must contain a number")
    if errors:
        raise ValidationError("Password does not meet policy", details=errors)


def new_opaque_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def hash_ip(ip: str, secret: str) -> str:
    return hmac.new(secret.encode(), ip.encode(), hashlib.sha256).hexdigest()[:32]


def sign_csrf(settings: Settings, token: str | None = None) -> str:
    raw = token or new_opaque_token(24)
    signature = hmac.new(
        settings.secret_key.encode(), raw.encode(), hashlib.sha256
    ).hexdigest()
    return f"{raw}.{signature}"


@dataclass(frozen=True)
class CsrfCheck:
    valid: bool
    reason: str | None = None


def verify_signed_csrf(settings: Settings, signed_token: str | None) -> CsrfCheck:
    if not signed_token or "." not in signed_token:
        return CsrfCheck(False, "missing_csrf_token")
    raw, signature = signed_token.rsplit(".", 1)
    expected = hmac.new(
        settings.secret_key.encode(), raw.encode(), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(signature, expected):
        return CsrfCheck(False, "invalid_csrf_signature")
    return CsrfCheck(True)


def csrf_token_digest(settings: Settings, signed_token: str) -> str:
    """Digest stored on a server-side session so a cookie cannot be swapped."""
    return hmac.new(
        settings.secret_key.encode(), signed_token.encode(), hashlib.sha256
    ).hexdigest()


def active_issue_public(status: str) -> bool:
    from app.models.enums import IssueStatus

    return status in {
        IssueStatus.PUBLISHED.value,
        IssueStatus.ASSIGNED.value,
        IssueStatus.ACKNOWLEDGED.value,
        IssueStatus.IN_PROGRESS.value,
        IssueStatus.RESOLUTION_SUBMITTED.value,
        IssueStatus.VERIFICATION_PENDING.value,
        IssueStatus.RESOLVED.value,
        IssueStatus.REOPENED.value,
    }
