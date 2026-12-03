"""City, ward, jurisdiction, department and officer models."""

from __future__ import annotations

import uuid
from datetime import datetime

from geoalchemy2 import Geography
from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models._types import jsonb_column


class City(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "cities"

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    state: Mapped[str] = mapped_column(String(120), nullable=False)
    country: Mapped[str] = mapped_column(String(80), nullable=False, server_default="India")
    code: Mapped[str] = mapped_column(String(24), unique=True, nullable=False)
    boundary = mapped_column(Geography(geometry_type="POLYGON", srid=4326))
    center_lat: Mapped[float | None] = mapped_column()
    center_lon: Mapped[float | None] = mapped_column()
    timezone: Mapped[str] = mapped_column(
        String(64), nullable=False, server_default="Asia/Kolkata"
    )
    is_demo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    attributes: Mapped[dict] = jsonb_column()

class Ward(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "wards"

    city_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    boundary = mapped_column(Geography(geometry_type="POLYGON", srid=4326))
    is_demo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    attributes: Mapped[dict] = jsonb_column()

    __table_args__ = (
        UniqueConstraint("city_id", "code", name="uq_wards_city_code"),
    )


class Jurisdiction(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "jurisdictions"

    city_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ward_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("wards.id", ondelete="SET NULL"), index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    code: Mapped[str] = mapped_column(String(48), nullable=False)
    boundary = mapped_column(Geography(geometry_type="POLYGON", srid=4326))
    is_demo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    attributes: Mapped[dict] = jsonb_column()

    __table_args__ = (
        UniqueConstraint("city_id", "code", name="uq_jurisdictions_city_code"),
    )


class Department(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "departments"

    city_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    code: Mapped[str] = mapped_column(String(48), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    contact_note: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    is_demo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    attributes: Mapped[dict] = jsonb_column()

    __table_args__ = (
        UniqueConstraint("city_id", "code", name="uq_departments_city_code"),
    )


class DepartmentIssueRule(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Verified, jurisdiction-specific routing rule.

    A universal hardcoded mapping is deliberately avoided: if no active rule
    exists the issue is routed to manual review.
    """

    __tablename__ = "department_issue_rules"

    city_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    jurisdiction_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("jurisdictions.id", ondelete="CASCADE"), index=True
    )
    department_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("departments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    subcategory: Mapped[str | None] = mapped_column(String(80), index=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    verified_source_url: Mapped[str | None] = mapped_column(String(1000))
    source_note: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[int] = mapped_column(
        Integer, nullable=False, default=100, server_default=text("100")
    )
    attributes: Mapped[dict] = jsonb_column()

    __table_args__ = (
        Index("ix_department_issue_rules_lookup", "city_id", "category", "subcategory"),
        Index("ix_department_issue_rules_city_active", "city_id", "is_active"),
    )


class Officer(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "officers"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    department_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    jurisdiction_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("jurisdictions.id", ondelete="SET NULL"), index=True
    )
    employee_code: Mapped[str | None] = mapped_column(String(64))
    designation: Mapped[str | None] = mapped_column(String(120))
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    is_demo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    attributes: Mapped[dict] = jsonb_column()

    __table_args__ = (
        UniqueConstraint(
            "department_id", "employee_code", name="uq_officers_department_employee"
        ),
        Index("ix_officers_department_jurisdiction", "department_id", "jurisdiction_id"),
    )
