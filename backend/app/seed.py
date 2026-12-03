"""Idempotent development seed data.

Every synthetic record is marked `is_demo=true`. Demo passwords come from the
environment and seeding is disabled in production. These fictional accounts do
not represent real officials.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.ai.client import GeminiGateway
from app.geo.pune_demo import demo_wards, demo_issues, PUNE_AREAS
from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import dispose_engine, get_session_factory
from app.models.enums import (
    AssignmentStatus,
    DestinationType,
    EdgeCondition,
    EdgeVerification,
    IssueCategory,
    IssueStatus,
    KnowledgeProvenance,
    LinkType,
    NodeType,
    PublicMediaStatus,
    ReportStatus,
    RoleCode,
    Severity,
    VerificationOutcome,
    VerificationType,
)
from app.models.geospatial import (
    EssentialDestination,
    GraphEdge,
    GraphNode,
    IssueEdgeLink,
)
from app.models.government import (
    City,
    Department,
    DepartmentIssueRule,
    Jurisdiction,
    Officer,
    Ward,
)
from app.models.identity import MobilityProfile, Role, User, UserRole
from app.models.knowledge import KnowledgeDocument
from app.models.reporting import (
    Issue,
    IssueReportLink,
    IssueStatusHistory,
    Report,
    VerificationEvent,
)
from app.services.auth import bootstrap_roles
from app.services.knowledge import ingest_knowledge_document

logger = logging.getLogger(__name__)

CITY_BOUNDARY = (
    "SRID=4326;POLYGON((73.75 18.42,73.95 18.42,73.95 18.60,73.75 18.60,73.75 18.42))"
)

WARD_DEFINITIONS = [
    (
        "Kothrud (Demo)",
        "WARD-KOTHRUD",
        "SRID=4326;POLYGON((73.78 18.48,73.84 18.48,73.84 18.54,73.78 18.54,73.78 18.48))",
        (73.81, 18.51),
    ),
    (
        "Shivajinagar (Demo)",
        "WARD-SHIVAJINAGAR",
        "SRID=4326;POLYGON((73.83 18.50,73.89 18.50,73.89 18.57,73.83 18.57,73.83 18.50))",
        (73.86, 18.53),
    ),
    (
        "Kasba Peth (Demo)",
        "WARD-KASBA",
        "SRID=4326;POLYGON((73.86 18.49,73.92 18.49,73.92 18.55,73.86 18.55,73.86 18.49))",
        (73.89, 18.52),
    ),
]

DEPARTMENTS = [
    ("Roads Department (Demo)", "ROADS", "Synthetic demo road maintenance department"),
    (
        "Pedestrian Infrastructure (Demo)",
        "PEDESTRIAN",
        "Synthetic demo footpath and accessibility department",
    ),
    ("Sanitation Department (Demo)", "SANITATION", "Synthetic demo sanitation department"),
    (
        "Water and Drainage (Demo)",
        "DRAINAGE",
        "Synthetic demo drainage department",
    ),
    (
        "Public Infrastructure (Demo)",
        "PUBLIC_INFRA",
        "Synthetic demo streetlight and public asset department",
    ),
]

CATEGORY_DEPARTMENTS = {
    "ROAD": "ROADS",
    "PEDESTRIAN": "PEDESTRIAN",
    "SANITATION": "SANITATION",
    "WATER_AND_DRAINAGE": "DRAINAGE",
    "PUBLIC_INFRASTRUCTURE": "PUBLIC_INFRA",
}

DEMO_NODES = [
    ("demo-n1", "Demo Residence", 18.5000, 73.8000, NodeType.ACCESS_POINT),
    ("demo-n2", "Demo Lane Junction", 18.5010, 73.8020, NodeType.JUNCTION),
    ("demo-n3", "Demo Crossing", 18.5020, 73.8040, NodeType.JUNCTION),
    ("demo-n4", "Demo Hospital Approach", 18.5030, 73.8060, NodeType.JUNCTION),
    ("demo-n5", "Demo Hospital", 18.5045, 73.8080, NodeType.DESTINATION),
    ("demo-n6", "Demo School", 18.5060, 73.8010, NodeType.DESTINATION),
    ("demo-n7", "Demo Metro Station", 18.5080, 73.8030, NodeType.DESTINATION),
    ("demo-n8", "Demo Bus Stop", 18.5085, 73.7990, NodeType.DESTINATION),
]

DEMO_EDGES = [
    ("demo-e1", "demo-n1", "demo-n2", 220.0, EdgeCondition.GOOD, False, None, None, True, "footpath"),
    ("demo-e2", "demo-n2", "demo-n3", 210.0, EdgeCondition.FAIR, False, 1.5, None, True, "crosswalk"),
    ("demo-e3", "demo-n3", "demo-n4", 250.0, EdgeCondition.POOR, False, 1.2, None, False, "crosswalk"),
    ("demo-e4", "demo-n4", "demo-n5", 180.0, EdgeCondition.GOOD, False, 2.0, None, True, "footpath"),
    ("demo-e5", "demo-n2", "demo-n6", 320.0, EdgeCondition.FAIR, True, 1.8, None, True, None),
    ("demo-e6", "demo-n6", "demo-n7", 260.0, EdgeCondition.GOOD, False, 1.6, None, True, "footpath"),
    ("demo-e7", "demo-n7", "demo-n8", 150.0, EdgeCondition.UNKNOWN, False, None, None, False, "footpath"),
    ("demo-e8", "demo-n2", "demo-n7", 420.0, EdgeCondition.POOR, False, 0.9, None, True, "footpath"),
    ("demo-e9", "demo-n4", "demo-n6", 280.0, EdgeCondition.UNKNOWN, False, None, None, False, None),
    ("demo-e10", "demo-n3", "demo-n7", 360.0, EdgeCondition.GOOD, False, 1.5, True, True, "crosswalk"),
]

DEMO_DESTINATIONS = [
    ("Demo General Hospital", DestinationType.HOSPITAL, "demo-n5", 18.5045, 73.8080),
    ("Demo Municipal School", DestinationType.SCHOOL, "demo-n6", 18.5060, 73.8010),
    ("Demo Metro Station", DestinationType.METRO_STATION, "demo-n7", 18.5080, 73.8030),
    ("Demo Bus Stop", DestinationType.BUS_STOP, "demo-n8", 18.5085, 73.7990),
]


def _polygon_centroid(wkt: str) -> tuple[float, float]:
    # Square demo wards; average unique vertices is sufficient.
    body = wkt.split("((", 1)[1].rsplit("))", 1)[0]
    coords = [tuple(float(v) for v in pair.split()) for pair in body.split(",")]
    unique = list(dict.fromkeys(coords))
    return (
        sum(lon for lon, _ in unique) / len(unique),
        sum(lat for _, lat in unique) / len(unique),
    )


async def _get_or_create_role(db, code: RoleCode) -> Role:
    role = await db.scalar(select(Role).where(Role.code == code.value))
    if role is None:
        raise RuntimeError(f"Role {code.value} missing; bootstrap failed")
    return role


async def _seed_user(
    db,
    *,
    email: str,
    full_name: str,
    password: str,
    role_code: RoleCode,
    is_demo: bool,
) -> User | None:
    existing = await db.scalar(select(User).where(User.email == email))
    if existing is not None:
        return None
    user = User(
        email=email,
        password_hash=hash_password(password),
        full_name=full_name,
        is_active=True,
        is_demo=is_demo,
    )
    db.add(user)
    await db.flush()
    role = await _get_or_create_role(db, role_code)
    db.add(UserRole(user_id=user.id, role_id=role.id))
    return user


def _line_wkt(a: GraphNode, b: GraphNode) -> str:
    return f"SRID=4326;LINESTRING({a.point_lon} {a.point_lat},{b.point_lon} {b.point_lat})"


async def seed_demo_data() -> dict:
    settings = get_settings()
    if settings.is_production:
        raise RuntimeError("Demo seeding is disabled in production")
    if not settings.seed_demo_data:
        raise RuntimeError("SEED_DEMO_DATA must be true to seed demo records")
    if not settings.demo_password:
        raise RuntimeError("DEMO_PASSWORD must be set to seed demo accounts")
    summary: dict[str, int] = {}
    factory = get_session_factory()
    async with factory() as db:
        await bootstrap_roles(db)

        city = await db.scalar(select(City).where(City.code == "PUNE"))
        if city is None:
            city = City(
                name="Pune (Demo)",
                state="Maharashtra",
                country="India",
                code="PUNE",
                boundary=CITY_BOUNDARY,
                center_lat=18.5204,
                center_lon=73.8567,
                is_demo=True,
                attributes={"demo_notice": "Synthetic demo boundaries for development only"},
            )
            db.add(city)
            await db.flush()
            summary["cities"] = 1

        if not city.is_demo:
            raise RuntimeError("Refusing to attach synthetic seed data to a non-demo Pune city")

        wards: dict[str, Ward] = {}
        jurisdictions: dict[str, Jurisdiction] = {}
        for name, code, boundary, centroid in [*WARD_DEFINITIONS, *demo_wards()]:
            ward = await db.scalar(select(Ward).where(Ward.city_id == city.id, Ward.code == code))
            if ward is None:
                ward = Ward(
                    city_id=city.id,
                    name=name,
                    code=code,
                    boundary=boundary,
                    is_demo=True,
                )
                db.add(ward)
                await db.flush()
            wards[code] = ward
            jurisdiction = await db.scalar(
                select(Jurisdiction).where(
                    Jurisdiction.city_id == city.id, Jurisdiction.code == code + "-J"
                )
            )
            if jurisdiction is None:
                jurisdiction = Jurisdiction(
                    city_id=city.id,
                    ward_id=ward.id,
                    name=f"{name} Jurisdiction",
                    code=code + "-J",
                    boundary=boundary,
                    is_demo=True,
                )
                db.add(jurisdiction)
                await db.flush()
            jurisdictions[code] = jurisdiction
        summary["wards"] = len(wards)

        departments: dict[str, Department] = {}
        for name, code, description in DEPARTMENTS:
            department = await db.scalar(
                select(Department).where(Department.city_id == city.id, Department.code == code)
            )
            if department is None:
                department = Department(
                    city_id=city.id,
                    name=name,
                    code=code,
                    description=description,
                    contact_note="Synthetic demo record. Not a real municipal contact.",
                    is_demo=True,
                )
                db.add(department)
                await db.flush()
            departments[code] = department
        summary["departments"] = len(departments)

        rule_count = 0
        for category, department_code in CATEGORY_DEPARTMENTS.items():
            department = departments[department_code]
            existing_rule = await db.scalar(
                select(DepartmentIssueRule).where(
                    DepartmentIssueRule.city_id == city.id,
                    DepartmentIssueRule.category == category,
                    DepartmentIssueRule.jurisdiction_id.is_(None),
                    DepartmentIssueRule.department_id == department.id,
                )
            )
            if existing_rule is None:
                db.add(
                    DepartmentIssueRule(
                        city_id=city.id,
                        jurisdiction_id=None,
                        department_id=department.id,
                        category=category,
                        subcategory=None,
                        is_active=True,
                        source_note="Synthetic demo routing rule; not an official mandate",
                        priority=100,
                    )
                )
                rule_count += 1
        # Jurisdiction-specific pedestrian override in Kothrud.
        kothrud_j = jurisdictions["WARD-KOTHRUD"]
        existing_override = await db.scalar(
            select(DepartmentIssueRule).where(
                DepartmentIssueRule.jurisdiction_id == kothrud_j.id,
                DepartmentIssueRule.category == "PEDESTRIAN",
            )
        )
        if existing_override is None:
            db.add(
                DepartmentIssueRule(
                    city_id=city.id,
                    jurisdiction_id=kothrud_j.id,
                    department_id=departments["PEDESTRIAN"].id,
                    category="PEDESTRIAN",
                    subcategory=None,
                    is_active=True,
                    source_note="Synthetic demo jurisdiction override",
                    priority=10,
                )
            )
            rule_count += 1
        summary["rules"] = rule_count
        await db.flush()

        citizen = await _seed_user(
            db,
            email=settings.seed_citizen_email,
            full_name="Demo Citizen (Fictional)",
            password=settings.demo_password,
            role_code=RoleCode.CITIZEN,
            is_demo=True,
        )
        officer_user = await _seed_user(
            db,
            email=settings.seed_officer_email,
            full_name="Demo Officer (Fictional)",
            password=settings.demo_password,
            role_code=RoleCode.MUNICIPAL_OFFICER,
            is_demo=True,
        )
        admin_user = await _seed_user(
            db,
            email=settings.seed_admin_email,
            full_name="Demo Municipal Admin (Fictional)",
            password=settings.demo_password,
            role_code=RoleCode.MUNICIPAL_ADMIN,
            is_demo=True,
        )
        platform_user = await _seed_user(
            db,
            email=settings.seed_platform_admin_email,
            full_name="Demo Platform Admin (Fictional)",
            password=settings.demo_password,
            role_code=RoleCode.PLATFORM_ADMIN,
            is_demo=True,
        )
        await db.flush()
        citizen = citizen or await db.scalar(select(User).where(User.email == settings.seed_citizen_email))
        officer_user = officer_user or await db.scalar(select(User).where(User.email == settings.seed_officer_email))
        admin_user = admin_user or await db.scalar(select(User).where(User.email == settings.seed_admin_email))
        platform_user = platform_user or await db.scalar(select(User).where(User.email == settings.seed_platform_admin_email))
        summary["users"] = sum(1 for u in (citizen, officer_user, admin_user, platform_user) if u)

        if officer_user is not None:
            officer = await db.scalar(select(Officer).where(Officer.user_id == officer_user.id))
            if officer is None:
                db.add(
                    Officer(
                        user_id=officer_user.id,
                        department_id=departments["PEDESTRIAN"].id,
                        jurisdiction_id=jurisdictions["WARD-KOTHRUD"].id,
                        employee_code="DEMO-OFFICER-01",
                        designation="Demo Field Officer",
                        is_demo=True,
                    )
                )
        if admin_user is not None:
            admin_officer = await db.scalar(select(Officer).where(Officer.user_id == admin_user.id))
            if admin_officer is None:
                db.add(
                    Officer(
                        user_id=admin_user.id,
                        department_id=departments["ROADS"].id,
                        jurisdiction_id=None,
                        employee_code="DEMO-ADMIN-01",
                        designation="Demo Municipal Administrator",
                        is_demo=True,
                    )
                )
        if citizen is not None:
            profile = await db.scalar(
                select(MobilityProfile).where(
                    MobilityProfile.user_id == citizen.id,
                    MobilityProfile.profile_type == "GENERAL",
                )
            )
            if profile is None:
                db.add(
                    MobilityProfile(
                        user_id=citizen.id,
                        profile_type="GENERAL",
                        is_default=True,
                        preferences={},
                    )
                )
        await db.flush()

        # ------------------------------------------------ demo pedestrian graph
        nodes: dict[str, GraphNode] = {}
        for key, name, lat, lon, node_type in DEMO_NODES:
            osm_id = -abs(int(hashlib.sha256(key.encode()).hexdigest()[:8], 16))
            node = await db.scalar(
                select(GraphNode).where(GraphNode.city_id == city.id, GraphNode.osm_id == osm_id)
            )
            if node is None:
                node = GraphNode(
                    city_id=city.id,
                    osm_id=osm_id,
                    name=name,
                    node_type=node_type,
                    location=f"SRID=4326;POINT({lon} {lat})",
                    is_demo=True,
                )
                db.add(node)
                await db.flush()
            node.point_lat = lat  # type: ignore[attr-defined]
            node.point_lon = lon  # type: ignore[attr-defined]
            nodes[key] = node
        summary["graph_nodes"] = len(nodes)

        edges: dict[str, GraphEdge] = {}
        for key, from_key, to_key, length, condition, stairs, width, ramp, verified, crossing in DEMO_EDGES:
            from_node = nodes[from_key]
            to_node = nodes[to_key]
            edge = await db.scalar(
                select(GraphEdge).where(
                    GraphEdge.city_id == city.id,
                    GraphEdge.from_node_id == from_node.id,
                    GraphEdge.to_node_id == to_node.id,
                )
            )
            if edge is None:
                edge = GraphEdge(
                    city_id=city.id,
                    from_node_id=from_node.id,
                    to_node_id=to_node.id,
                    name=f"Demo footpath {key}",
                    length_m=length,
                    geometry=_line_wkt(from_node, to_node),
                    surface="asphalt" if key not in {"demo-e1", "demo-e6"} else "paver",
                    condition=condition,
                    width_m=width,
                    is_stairs=stairs,
                    has_ramp=ramp,
                    crossing_type=crossing,
                    verification_status=EdgeVerification.VERIFIED
                    if verified
                    else EdgeVerification.UNVERIFIED,
                    last_verified_at=datetime.now(timezone.utc) - timedelta(days=20)
                    if verified
                    else None,
                    is_demo=True,
                    user_attributes={},
                )
                db.add(edge)
                await db.flush()
            edges[key] = edge
        summary["graph_edges"] = len(edges)

        destinations = 0
        for name, dest_type, node_key, lat, lon in DEMO_DESTINATIONS:
            existing_dest = await db.scalar(
                select(EssentialDestination).where(
                    EssentialDestination.city_id == city.id,
                    EssentialDestination.name == name,
                )
            )
            if existing_dest is None:
                db.add(
                    EssentialDestination(
                        city_id=city.id,
                        name=name,
                        destination_type=dest_type,
                        location=f"SRID=4326;POINT({lon} {lat})",
                        node_id=nodes[node_key].id,
                        address="Synthetic demo location, Pune",
                        is_demo=True,
                    )
                )
                destinations += 1
        for code, name, lat, lon in PUNE_AREAS:
            destination_name = f"DEMO — {name} bus stop (fictional)"
            exists = await db.scalar(select(EssentialDestination).where(
                EssentialDestination.city_id == city.id, EssentialDestination.name == destination_name,
            ))
            if exists is None:
                db.add(EssentialDestination(
                    city_id=city.id, name=destination_name, destination_type=DestinationType.BUS_STOP,
                    location=f"SRID=4326;POINT({lon} {lat})", is_demo=True,
                    address=f"Approximate demo location in {name}, Pune; not a real transit stop",
                ))
                destinations += 1
        summary["destinations"] = destinations
        await db.flush()

        # ------------------------------------------------------ demo issues
        demo_issue_specs = [
            {
                "reference": "AGI-DEMO-0001",
                "title": "DEMO — Blocked pedestrian crossing near hospital route",
                "description": (
                    "Synthetic demo issue: a blocked pedestrian crossing on the path to the demo hospital. "
                    "Marked DEMO; not a real municipal record."
                ),
                "category": IssueCategory.PEDESTRIAN,
                "subcategory": "blocked_crossing",
                "severity": Severity.HIGH,
                "status": IssueStatus.PUBLISHED,
                "lat": 18.5015,
                "lon": 73.8030,
                "department": "PEDESTRIAN",
                "ward": "WARD-KOTHRUD",
                "confirmations": 4,
                "edge": "demo-e3",
            },
            {
                "reference": "AGI-DEMO-0002",
                "title": "DEMO — Overflowing public bin at market junction",
                "description": (
                    "Synthetic demo issue: garbage accumulation near a demo market. Resolved verification "
                    "is fictional and retained to demonstrate the workflow."
                ),
                "category": IssueCategory.SANITATION,
                "subcategory": "garbage_accumulation",
                "severity": Severity.MEDIUM,
                "status": IssueStatus.RESOLVED,
                "lat": 18.5075,
                "lon": 73.8035,
                "department": "SANITATION",
                "ward": "WARD-KOTHRUD",
                "confirmations": 2,
                "edge": None,
            },
            {
                "reference": "AGI-DEMO-0003",
                "title": "DEMO — Broken streetlight on demo footpath",
                "description": (
                    "Synthetic demo issue: a streetlight is out along a demo pedestrian route. "
                    "Work is marked in progress for demonstration only."
                ),
                "category": IssueCategory.PUBLIC_INFRASTRUCTURE,
                "subcategory": "broken_streetlight",
                "severity": Severity.MEDIUM,
                "status": IssueStatus.IN_PROGRESS,
                "lat": 18.5060,
                "lon": 73.8010,
                "department": "PUBLIC_INFRA",
                "ward": "WARD-KOTHRUD",
                "confirmations": 1,
                "edge": None,
            },
        ]
        demo_issue_specs.extend(demo_issues())
        created_issues = 0
        created_reports = 0
        now = datetime.now(timezone.utc)
        officer_row = (
            await db.scalar(select(Officer).where(Officer.user_id == officer_user.id))
            if officer_user
            else None
        )
        for spec in demo_issue_specs:
            issue = await db.scalar(select(Issue).where(Issue.public_reference == spec["reference"]))
            if issue is not None:
                continue
            ward = wards[spec["ward"]]
            jurisdiction = jurisdictions[spec["ward"]]
            issue = Issue(
                public_reference=spec["reference"],
                title=spec["title"],
                description=spec["description"],
                category=spec["category"],
                subcategory=spec["subcategory"],
                severity=spec["severity"],
                status=spec["status"],
                is_public=True,
                city_id=city.id,
                ward_id=ward.id,
                jurisdiction_id=jurisdiction.id,
                department_id=departments[spec["department"]].id,
                location=f"SRID=4326;POINT({spec['lon']} {spec['lat']})",
                address_text=spec.get("address", "Synthetic demo address, Pune"),
                first_reported_at=now - timedelta(days=20),
                last_verified_at=now - timedelta(days=5)
                if spec["status"] == IssueStatus.RESOLVED
                else None,
                resolved_at=now - timedelta(days=2)
                if spec["status"] == IssueStatus.RESOLVED
                else None,
                confirmation_count=spec["confirmations"],
                report_count=1,
                created_by_ai=False,
                is_demo=True,
                attributes={"demo_notice": "Synthetic demo issue", "affected_mobility_profiles": ["WHEELCHAIR"]},
            )
            db.add(issue)
            await db.flush()
            created_issues += 1
            report = Report(
                citizen_id=citizen.id if citizen else platform_user.id,
                status=ReportStatus.CONSOLIDATED,
                title=spec["title"],
                description=spec["description"],
                language="en",
                location=f"SRID=4326;POINT({spec['lon']} {spec['lat']})",
                address_text=spec.get("address", "Synthetic demo address, Pune"),
                gps_consent=True,
                city_id=city.id,
                ward_id=ward.id,
                jurisdiction_id=jurisdiction.id,
                submitted_at=now - timedelta(days=20),
                citizen_confirmed_at=now - timedelta(days=19),
                is_demo=True,
                attributes={},
            )
            db.add(report)
            await db.flush()
            created_reports += 1
            db.add(
                IssueReportLink(
                    issue_id=issue.id,
                    report_id=report.id,
                    link_type=LinkType.PRIMARY,
                    linked_by=citizen.id if citizen else None,
                    notes="Synthetic demo primary report",
                )
            )
            history_entries = [
                (None, IssueStatus.PENDING_REVIEW, admin_user.id if admin_user else None, "Demo report entered moderation", 19),
                (IssueStatus.PENDING_REVIEW, IssueStatus.PUBLISHED, admin_user.id if admin_user else None, "Demo moderation approval", 18),
            ]
            if spec["status"] in {IssueStatus.IN_PROGRESS, IssueStatus.RESOLVED}:
                history_entries.extend(
                    [
                        (IssueStatus.PUBLISHED, IssueStatus.ASSIGNED, admin_user.id if admin_user else None, "Demo assignment", 15),
                        (IssueStatus.ASSIGNED, IssueStatus.ACKNOWLEDGED, officer_user.id if officer_user else None, "Demo assignment accepted", 14),
                        (IssueStatus.ACKNOWLEDGED, IssueStatus.IN_PROGRESS, officer_user.id if officer_user else None, "Demo work started", 12),
                    ]
                )
            if spec["status"] == IssueStatus.RESOLVED:
                history_entries.extend(
                    [
                        (IssueStatus.IN_PROGRESS, IssueStatus.RESOLUTION_SUBMITTED, officer_user.id if officer_user else None, "Demo completion evidence", 5),
                        (IssueStatus.RESOLUTION_SUBMITTED, IssueStatus.VERIFICATION_PENDING, officer_user.id if officer_user else None, "Demo verification queue", 5),
                        (IssueStatus.VERIFICATION_PENDING, IssueStatus.RESOLVED, admin_user.id if admin_user else None, "Demo human verification", 2),
                    ]
                )
            for previous, new, actor, reason, days_ago in history_entries:
                db.add(
                    IssueStatusHistory(
                        issue_id=issue.id,
                        previous_status=previous,
                        new_status=new,
                        actor_user_id=actor,
                        actor_role="SYSTEM" if actor is None else (
                            RoleCode.MUNICIPAL_OFFICER.value
                            if actor == (officer_user.id if officer_user else None)
                            else RoleCode.MUNICIPAL_ADMIN.value
                        ),
                        reason=reason,
                        attributes={"demo": True},
                        created_at=now - timedelta(days=days_ago),
                    )
                )
            if spec["status"] == IssueStatus.RESOLVED:
                db.add(
                    VerificationEvent(
                        issue_id=issue.id,
                        verification_type=VerificationType.HUMAN_VERIFICATION,
                        submitted_by=admin_user.id if admin_user else None,
                        outcome=VerificationOutcome.VERIFIED_RESOLVED,
                        ai_output={
                            "suggested_outcome": "VERIFIED_RESOLVED",
                            "note": "Synthetic demo verification; not a real repair.",
                        },
                        notes="Synthetic demo verification decision",
                        decided_by=admin_user.id if admin_user else None,
                        decided_at=now - timedelta(days=2),
                        evidence_taken_at=now - timedelta(days=3),
                    )
                )
            if officer_row is not None and spec["status"] in {
                IssueStatus.IN_PROGRESS,
                IssueStatus.RESOLVED,
            }:
                from app.models.reporting import IssueAssignment

                db.add(
                    IssueAssignment(
                        issue_id=issue.id,
                        officer_id=officer_row.id,
                        assigned_by=(admin_user.id if admin_user else platform_user.id),
                        status=AssignmentStatus.ACCEPTED,
                        reason="Synthetic demo assignment",
                        assigned_at=now - timedelta(days=15),
                        responded_at=now - timedelta(days=14),
                        sla_due_at=now + timedelta(days=2),
                        completed_at=now - timedelta(days=5)
                        if spec["status"] == IssueStatus.RESOLVED
                        else None,
                    )
                )
            if spec["edge"] and spec["edge"] in edges:
                db.add(
                    IssueEdgeLink(
                        issue_id=issue.id,
                        edge_id=edges[spec["edge"]].id,
                        match_status="CONFIRMED",
                        confidence=0.9,
                        distance_m=3.2,
                        notes="Synthetic demo edge link",
                    )
                )
        summary["issues"] = created_issues
        summary["reports"] = created_reports
        await db.commit()

        # ---------------------------------------- synthetic civic knowledge demo
        existing_doc = await db.scalar(
            select(KnowledgeDocument).where(
                KnowledgeDocument.checksum
                == hashlib.sha256(SYNTHETIC_KNOWLEDGE.encode()).hexdigest()
            )
        )
        if existing_doc is None and settings.ai_mode != "disabled":
            try:
                await ingest_knowledge_document(
                    db,
                    title="SYNTHETIC DEMO — ACCESSGRID civic workflow notes",
                    publisher="ACCESSGRID AI synthetic test fixture",
                    source_url="https://example.org/accessgrid/synthetic-demo-civic-notes",
                    provenance=KnowledgeProvenance.SYNTHETIC_DEMO,
                    content=SYNTHETIC_KNOWLEDGE.encode(),
                    doc_type="TEXT",
                    published_at=datetime.now(timezone.utc).date(),
                    admin_id=platform_user.id if platform_user else admin_user.id,
                    is_demo=True,
                )
                summary["knowledge_documents"] = 1
            except Exception as exc:  # noqa: BLE001
                logger.warning("seed_knowledge_failed", extra={"error": str(exc)})
                await db.rollback()

    summary["demo_accounts"] = {
        "citizen": settings.seed_citizen_email,
        "officer": settings.seed_officer_email,
        "municipal_admin": settings.seed_admin_email,
        "platform_admin": settings.seed_platform_admin_email,
        "password_source": "DEMO_PASSWORD environment variable",
    }
    return summary


SYNTHETIC_KNOWLEDGE = """SYNTHETIC DEMO DOCUMENT — NOT A REAL GOVERNMENT DOCUMENT.

This document exists only to exercise the ACCESSGRID source-backed retrieval workflow.
It does not describe real municipal procedures, contacts, deadlines or legal obligations.

Pedestrian infrastructure and accessibility (synthetic):
- A missing ramp can make a footpath unusable for wheelchair users and people using strollers.
- A blocked pedestrian crossing may increase detour distance to hospitals and transit stops.
- Surface defects such as potholes and broken footpaths should be inspected before assigning a repair.
- Evidence freshness matters: an unverified photograph older than six months is weak evidence.

Synthetic complaint workflow note:
1. A citizen reviews and confirms an AI-assisted complaint draft.
2. Moderation approves publication only after checking for sensitive media.
3. A responsible department officer acknowledges the internal assignment.
4. Completion evidence is compared before and after, but a human decision is required.
5. Administrative completion does not by itself certify physical accessibility.

All facts above are synthetic and must not be quoted as official Pune municipal policy.
"""


async def _main() -> None:
    logging.basicConfig(level="INFO")
    summary = await seed_demo_data()
    print("Seeded:", summary)
    await dispose_engine()


if __name__ == "__main__":
    asyncio.run(_main())
