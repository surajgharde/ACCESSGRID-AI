"""Authentication and identity API schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models.enums import MobilityType, RoleCode
from app.schemas.common import ORMModel


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    full_name: str = Field(min_length=2, max_length=200)
    phone: str | None = Field(default=None, max_length=32)
    mobility_profile: MobilityType | None = None

    @field_validator("full_name")
    @classmethod
    def _trim_name(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if len(cleaned) < 2:
            raise ValueError("full_name is too short")
        return cleaned

    @field_validator("phone")
    @classmethod
    def _trim_phone(cls, value: str | None) -> str | None:
        return value.strip() if value else None


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class CsrfTokenOut(BaseModel):
    csrf_token: str


class UserOut(ORMModel):
    id: uuid.UUID
    email: EmailStr
    full_name: str
    phone: str | None = None
    roles: list[str] = Field(default_factory=list)
    is_active: bool
    is_demo: bool
    created_at: datetime


class UserAdminOut(UserOut):
    last_login_at: datetime | None = None
    department_id: uuid.UUID | None = None
    jurisdiction_id: uuid.UUID | None = None


class MobilityProfileOut(ORMModel):
    id: uuid.UUID
    profile_type: MobilityType
    is_default: bool
    preferences: dict


class MeOut(UserOut):
    officer_id: uuid.UUID | None = None
    department_id: uuid.UUID | None = None
    jurisdiction_id: uuid.UUID | None = None
    city_id: uuid.UUID | None = None
    mobility_profiles: list[MobilityProfileOut] = Field(default_factory=list)


class CreateOfficerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    full_name: str = Field(min_length=2, max_length=200)
    temporary_password: str = Field(min_length=10, max_length=128)
    department_id: uuid.UUID
    jurisdiction_id: uuid.UUID | None = None
    employee_code: str | None = Field(default=None, max_length=64)
    designation: str | None = Field(default=None, max_length=120)
    role: RoleCode = RoleCode.MUNICIPAL_OFFICER

    @field_validator("role")
    @classmethod
    def _allowed_roles(cls, value: RoleCode) -> RoleCode:
        if value not in {RoleCode.MUNICIPAL_OFFICER, RoleCode.MUNICIPAL_ADMIN}:
            raise ValueError("Only municipal roles can be provisioned here")
        return value


class OfficerOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    email: EmailStr
    full_name: str
    department_id: uuid.UUID
    jurisdiction_id: uuid.UUID | None
    employee_code: str | None
    designation: str | None
    is_active: bool
    is_demo: bool


class SessionInfoOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    expires_at: datetime
    last_seen_at: datetime
    user_agent: str | None = None


class AuditLogOut(ORMModel):
    id: uuid.UUID
    actor_user_id: uuid.UUID | None
    action: str
    entity_type: str
    entity_id: str | None
    before: dict
    after: dict
    created_at: datetime
