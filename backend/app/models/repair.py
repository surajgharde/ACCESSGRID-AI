"""Repair candidates, simulations and budgeted repair plans."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.models._types import enum_column, jsonb_column, jsonb_list_column
from app.models.enums import (
    CostSource,
    RepairPlanStatus,
    SimulationStatus,
)


class RepairCandidate(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A proposed repair action.

    Cost is only accepted when supplied by an authorised user with a declared
    source. The platform must never fabricate repair costs.
    """

    __tablename__ = "repair_candidates"

    issue_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("issues.id", ondelete="CASCADE"), nullable=False, index=True
    )
    action: Mapped[str] = mapped_column(String(500), nullable=False)
    estimated_cost: Mapped[float | None] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(
        String(8), nullable=False, default="INR", server_default="INR"
    )
    cost_source: Mapped[CostSource | None] = enum_column(CostSource, "cost_source")
    cost_provided_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="PROPOSED", server_default="PROPOSED"
    )
    notes: Mapped[str | None] = mapped_column(Text)
    assumptions: Mapped[dict] = jsonb_column()
    created_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )

    __table_args__ = (
        CheckConstraint(
            "estimated_cost IS NULL OR estimated_cost >= 0",
            name="repair_cost_nonnegative",
        ),
        CheckConstraint(
            "estimated_cost IS NULL OR cost_source IS NOT NULL",
            name="repair_cost_requires_source",
        ),
        CheckConstraint("status IN ('PROPOSED', 'APPROVED', 'REJECTED')", name="repair_candidate_status"),
    )


class SimulationResult(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "simulation_results"

    city_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    candidate_ids: Mapped[list] = jsonb_list_column()
    status: Mapped[SimulationStatus] = enum_column(
        SimulationStatus,
        "simulation_status",
        nullable=False,
        default=SimulationStatus.PENDING,
        server_default=SimulationStatus.PENDING.value,
    )
    profiles: Mapped[list] = jsonb_list_column()
    input: Mapped[dict] = jsonb_column()
    metrics: Mapped[dict] = jsonb_column()
    solver_status: Mapped[str | None] = mapped_column(String(40))
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    is_demo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )


class RepairPlan(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "repair_plans"

    city_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    budget: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[RepairPlanStatus] = enum_column(
        RepairPlanStatus,
        "repair_plan_status",
        nullable=False,
        default=RepairPlanStatus.DRAFT,
        server_default=RepairPlanStatus.DRAFT.value,
    )
    objective: Mapped[str] = mapped_column(Text, nullable=False)
    total_estimated_cost: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    remaining_budget: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    solver_status: Mapped[str] = mapped_column(String(40), nullable=False)
    metrics: Mapped[dict] = jsonb_column()
    assumptions: Mapped[dict] = jsonb_column()
    created_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    is_demo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )

    __table_args__ = (
        CheckConstraint("budget >= 0", name="repair_plan_budget_nonnegative"),
        CheckConstraint("total_estimated_cost >= 0", name="repair_plan_cost_nonnegative"),
    )


class RepairPlanItem(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "repair_plan_items"

    plan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("repair_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    candidate_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("repair_candidates.id", ondelete="RESTRICT"), nullable=False
    )
    included: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    cost: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    rationale: Mapped[str | None] = mapped_column(Text)
    marginal_benefit: Mapped[dict] = jsonb_column()

    __table_args__ = (
        UniqueConstraint("plan_id", "candidate_id", name="uq_repair_plan_items_pair"),
        Index("ix_repair_plan_items_plan", "plan_id"),
    )
