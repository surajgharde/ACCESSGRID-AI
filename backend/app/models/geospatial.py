"""Pedestrian graph, assets, issue-edge matching and route snapshots."""

from __future__ import annotations

import uuid
from datetime import datetime

from geoalchemy2 import Geography
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.models._types import enum_column, jsonb_column
from app.models.enums import (
    DestinationType,
    EdgeCondition,
    EdgeIssueMatchStatus,
    EdgeVerification,
    NodeType,
)


class GraphNode(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "graph_nodes"

    city_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    osm_id: Mapped[int | None] = mapped_column(BigInteger, index=True)
    name: Mapped[str | None] = mapped_column(String(255))
    node_type: Mapped[NodeType] = enum_column(
        NodeType,
        "graph_node_type",
        nullable=False,
        default=NodeType.JUNCTION,
        server_default=NodeType.JUNCTION.value,
    )
    location = mapped_column(Geography(geometry_type="POINT", srid=4326), nullable=False)
    user_attributes: Mapped[dict] = jsonb_column()
    is_demo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )

    __table_args__ = (
        UniqueConstraint("city_id", "osm_id", name="uq_graph_nodes_city_osm"),
    )


class GraphEdge(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "graph_edges"

    city_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    from_node_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("graph_nodes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    to_node_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("graph_nodes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    osm_way_id: Mapped[int | None] = mapped_column(BigInteger, index=True)
    name: Mapped[str | None] = mapped_column(String(255))
    length_m: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    geometry = mapped_column(Geography(geometry_type="LINESTRING", srid=4326))
    surface: Mapped[str | None] = mapped_column(String(80))
    condition: Mapped[EdgeCondition] = enum_column(
        EdgeCondition,
        "edge_condition",
        nullable=False,
        default=EdgeCondition.UNKNOWN,
        server_default=EdgeCondition.UNKNOWN.value,
    )
    slope_pct: Mapped[float | None] = mapped_column(Numeric(6, 2))
    width_m: Mapped[float | None] = mapped_column(Numeric(6, 2))
    is_stairs: Mapped[bool | None] = mapped_column(Boolean)
    has_ramp: Mapped[bool | None] = mapped_column(Boolean)
    crossing_type: Mapped[str | None] = mapped_column(String(64))
    is_temporary: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    verification_status: Mapped[EdgeVerification] = enum_column(
        EdgeVerification,
        "edge_verification_status",
        nullable=False,
        default=EdgeVerification.UNVERIFIED,
        server_default=EdgeVerification.UNVERIFIED.value,
    )
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    user_attributes: Mapped[dict] = jsonb_column()
    is_demo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )

    __table_args__ = (
        CheckConstraint("length_m > 0", name="edge_length_positive"),
        CheckConstraint("from_node_id <> to_node_id", name="edge_no_self_loop"),
        Index("ix_graph_edges_city", "city_id"),
        Index("ix_graph_edges_from_to", "from_node_id", "to_node_id"),
    )


class InfrastructureAsset(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "infrastructure_assets"

    city_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    asset_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    name: Mapped[str | None] = mapped_column(String(255))
    location = mapped_column(Geography(geometry_type="POINT", srid=4326), nullable=False)
    osm_id: Mapped[int | None] = mapped_column(BigInteger)
    user_attributes: Mapped[dict] = jsonb_column()
    is_demo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )

class IssueEdgeLink(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "issue_edge_links"

    issue_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("issues.id", ondelete="CASCADE"), nullable=False, index=True
    )
    edge_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("graph_edges.id", ondelete="CASCADE"), nullable=False, index=True
    )
    match_status: Mapped[EdgeIssueMatchStatus] = enum_column(
        EdgeIssueMatchStatus,
        "edge_issue_match_status",
        nullable=False,
        default=EdgeIssueMatchStatus.PENDING,
        server_default=EdgeIssueMatchStatus.PENDING.value,
    )
    confidence: Mapped[float] = mapped_column(
        Numeric(4, 3), nullable=False, default=0.5, server_default="0.5"
    )
    distance_m: Mapped[float | None] = mapped_column(Numeric(8, 2))
    linked_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    notes: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        UniqueConstraint("issue_id", "edge_id", name="uq_issue_edge_links_pair"),
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="edge_link_confidence"),
    )


class EssentialDestination(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "essential_destinations"

    city_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    destination_type: Mapped[DestinationType] = enum_column(
        DestinationType, "destination_type", nullable=False, index=True
    )
    location = mapped_column(Geography(geometry_type="POINT", srid=4326), nullable=False)
    node_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("graph_nodes.id", ondelete="SET NULL"), index=True
    )
    address: Mapped[str | None] = mapped_column(String(500))
    user_attributes: Mapped[dict] = jsonb_column()
    is_demo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )

class RouteSnapshot(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "route_snapshots"

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    city_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("cities.id", ondelete="SET NULL"), index=True
    )
    mobility_profile: Mapped[str] = mapped_column(String(32), nullable=False)
    route_kind: Mapped[str] = mapped_column(
        String(32), nullable=False, default="RECOMMENDED", server_default="RECOMMENDED"
    )
    origin = mapped_column(Geography(geometry_type="POINT", srid=4326))
    destination = mapped_column(Geography(geometry_type="POINT", srid=4326))
    request: Mapped[dict] = jsonb_column()
    result: Mapped[dict] = jsonb_column()
    distance_m: Mapped[float | None] = mapped_column(Numeric(12, 2))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False, index=True
    )
