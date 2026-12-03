"""Municipal workflow, prioritisation, verification and optimisation tests."""

from __future__ import annotations

import io
import uuid
from datetime import datetime, timedelta, timezone

from httpx import AsyncClient
from PIL import Image
from sqlalchemy import func, select, update

from app.models.enums import (
    AssignmentStatus,
    CostSource,
    DestinationType,
    EdgeCondition,
    EdgeIssueMatchStatus,
    EdgeVerification,
    IssueCategory,
    IssueStatus,
    LinkType,
    MediaType,
    NodeType,
    PublicMediaStatus,
    RepairPlanStatus,
    ReportStatus,
    Severity,
    VerificationOutcome,
)
from app.models.geospatial import EssentialDestination, GraphEdge, GraphNode, IssueEdgeLink
from app.models.repair import RepairCandidate, RepairPlan
from app.models.reporting import (
    ExternalSubmission,
    Issue,
    IssueAssignment,
    ReportMedia,
    VerificationEvent,
)
from tests.factories import make_public_issue
from tests.graph_fixtures import seed_graph, seed_issue
from tests.utils import login


def png_bytes() -> bytes:
    image = Image.new("RGB", (40, 40), color=(90, 120, 80))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


async def _prepare_in_progress(
    admin_client: AsyncClient,
    officer_client: AsyncClient,
    db,
    database,
    *,
    edge_key: str = "e-cd",
    subcategory: str = "blocked_crossing",
    title: str = "Demo repair issue",
):
    graph = await seed_graph(db, database)
    issue = await seed_issue(
        db,
        database,
        graph,
        edge_key=edge_key,
        title=title,
        subcategory=subcategory,
        category=IssueCategory.PEDESTRIAN
        if subcategory in {"blocked_crossing", "missing_ramp", "broken_footpath"}
        else IssueCategory.ROAD,
    )
    await login(admin_client, "admin@example.com")
    assigned = await admin_client.post(
        f"/api/v1/authority/issues/{issue.id}/assign",
        json={"officer_id": str(database.officers["officer"].id), "reason": "Repair needed"},
    )
    assert assigned.status_code == 200, assigned.text
    await login(officer_client, "officer@example.com")
    assignments = await officer_client.get("/api/v1/authority/assignments/me")
    assignment_id = assignments.json()["items"][0]["id"]
    accepted = await officer_client.post(
        f"/api/v1/authority/assignments/{assignment_id}/respond",
        json={"accept": True},
    )
    assert accepted.status_code == 200, accepted.text
    started = await officer_client.post(
        f"/api/v1/authority/issues/{issue.id}/transition",
        json={"new_status": "IN_PROGRESS", "reason": "Started"},
    )
    assert started.status_code == 200, started.text
    return graph, issue


async def test_completion_evidence_verification_flow(
    client: AsyncClient, second_client: AsyncClient, db, database
) -> None:
    graph, issue = await _prepare_in_progress(client, second_client, db, database)

    evidence = await second_client.post(
        f"/api/v1/authority/issues/{issue.id}/evidence",
        files={"file": ("after.png", png_bytes(), "image/png")},
        data={"notes": "[verified] Repair completed", "latitude": "18.5020", "longitude": "73.8040"},
    )
    assert evidence.status_code == 200, evidence.text
    event = evidence.json()
    assert event["outcome"] == "PENDING"
    assert event["ai_output"]["suggested_outcome"] == "VERIFIED_RESOLVED"
    current = await second_client.get(f"/api/v1/authority/issues/{issue.id}")
    assert current.json()["status"] == "VERIFICATION_PENDING"

    await login(client, "admin@example.com")
    decision = await client.post(
        f"/api/v1/authority/verifications/{event['id']}/decide",
        json={"outcome": "VERIFIED_RESOLVED", "notes": "Inspected in person"},
    )
    assert decision.status_code == 200, decision.text
    assert decision.json()["outcome"] == "VERIFIED_RESOLVED"
    resolved = await client.get(f"/api/v1/authority/issues/{issue.id}")
    assert resolved.json()["status"] == "RESOLVED"
    assert resolved.json()["last_verified_at"] is not None

    public = await client.get(f"/api/v1/issues/{issue.id}")
    assert public.status_code == 200
    assert public.json()["status"] == "RESOLVED"


async def test_ai_never_auto_certifies_resolution(
    client: AsyncClient, second_client: AsyncClient, db, database
) -> None:
    graph, issue = await _prepare_in_progress(
        client, second_client, db, database, title="Partial repair issue"
    )
    evidence = await second_client.post(
        f"/api/v1/authority/issues/{issue.id}/evidence",
        files={"file": ("after.png", png_bytes(), "image/png")},
        data={"notes": "[partial] Only half the crossing was repaired"},
    )
    assert evidence.status_code == 200, evidence.text
    event_id = evidence.json()["id"]
    # AI suggests an outcome but the issue is not resolved automatically.
    still = await second_client.get(f"/api/v1/authority/issues/{issue.id}")
    assert still.json()["status"] == "VERIFICATION_PENDING"

    await login(client, "admin@example.com")
    decision = await client.post(
        f"/api/v1/authority/verifications/{event_id}/decide",
        json={"outcome": "PARTIALLY_RESOLVED", "notes": "Remaining defect needs work"},
    )
    assert decision.status_code == 200, decision.text
    partial = await client.get(f"/api/v1/authority/issues/{issue.id}")
    assert partial.json()["status"] == "IN_PROGRESS"


async def test_insufficient_evidence_keeps_verification_pending(
    client: AsyncClient, second_client: AsyncClient, db, database
) -> None:
    graph, issue = await _prepare_in_progress(client, second_client, db, database, title="Insufficient evidence")
    evidence = await second_client.post(
        f"/api/v1/authority/issues/{issue.id}/evidence",
        files={"file": ("after.png", png_bytes(), "image/png")},
        data={"notes": "[insufficient] Image is blurry"},
    )
    event_id = evidence.json()["id"]
    await login(client, "admin@example.com")
    decision = await client.post(
        f"/api/v1/authority/verifications/{event_id}/decide",
        json={"outcome": "INSUFFICIENT_EVIDENCE", "notes": "Need a clearer photo"},
    )
    assert decision.status_code == 200, decision.text
    still = await client.get(f"/api/v1/authority/issues/{issue.id}")
    assert still.json()["status"] == "VERIFICATION_PENDING"


async def test_priority_is_deterministic_and_manual_override(
    client: AsyncClient, db, database
) -> None:
    graph = await seed_graph(db, database)
    issue = await seed_issue(db, database, graph, title="Priority issue")
    await login(client, "admin@example.com")
    first = await client.get(f"/api/v1/authority/issues/{issue.id}/priority?persist=true")
    assert first.status_code == 200, first.text
    second = await client.get(f"/api/v1/authority/issues/{issue.id}/priority")
    assert second.status_code == 200
    assert first.json()["priority_score"] == second.json()["priority_score"]
    body = first.json()
    assert body["breakdown"]
    assert body["main_factors"]
    assert body["assumptions"]
    assert "formula_version" in body

    override = await client.post(
        f"/api/v1/authority/issues/{issue.id}/priority/override",
        json={"score": 91.5, "reason": "Political priority flagged by commissioner"},
    )
    assert override.status_code == 200, override.text
    assert override.json()["priority_score"] == 91.5
    assert override.json()["manual_override"]["score"] == 91.5
    assert override.json()["computed_score"] is not None


async def _seed_two_barrier_fixture(db, database):
    nodes = {}
    for key, lat, lon, name in [
        ("O", 18.5000, 73.8000, "Origin"),
        ("M", 18.5010, 73.8020, "Midpoint"),
        ("H", 18.5020, 73.8040, "Hospital"),
        ("Z", 18.5300, 73.8400, "Decoy location"),
    ]:
        node = GraphNode(
            city_id=database.city.id,
            name=name,
            node_type=NodeType.JUNCTION,
            location=f"SRID=4326;POINT({lon} {lat})",
            is_demo=True,
            user_attributes={},
        )
        db.add(node)
        await db.flush()
        nodes[key] = node
    edges = {}
    for key, a, b, length in [("o-m", "O", "M", 150.0), ("m-h", "M", "H", 160.0)]:
        node_a, node_b = nodes[a], nodes[b]
        coords = {
            "O": (18.5000, 73.8000),
            "M": (18.5010, 73.8020),
            "H": (18.5020, 73.8040),
        }
        edge = GraphEdge(
            city_id=database.city.id,
            from_node_id=node_a.id,
            to_node_id=node_b.id,
            name=key,
            length_m=length,
            geometry=(
                f"SRID=4326;LINESTRING({coords[a][1]} {coords[a][0]},"
                f"{coords[b][1]} {coords[b][0]})"
            ),
            condition=EdgeCondition.POOR,
            width_m=2.0,
            is_stairs=False,
            verification_status=EdgeVerification.VERIFIED,
            is_demo=True,
            user_attributes={},
        )
        db.add(edge)
        await db.flush()
        edges[key] = edge
    destination = EssentialDestination(
        city_id=database.city.id,
        name="Hospital Endpoint",
        destination_type=DestinationType.HOSPITAL,
        location="SRID=4326;POINT(73.8040 18.5020)",
        node_id=nodes["H"].id,
        is_demo=True,
        user_attributes={},
    )
    db.add(destination)
    issues = []
    for name, edge_key, lat, lon, severity, subcategory in [
        ("First barrier", "o-m", 18.5005, 73.8010, Severity.HIGH, "blocked_crossing"),
        ("Second barrier", "m-h", 18.5015, 73.8030, Severity.HIGH, "blocked_crossing"),
        ("Expensive decoy", None, 18.5300, 73.8400, Severity.CRITICAL, "damaged_road"),
    ]:
        issue = Issue(
            public_reference=f"AGI-B-{uuid.uuid4().hex[:8].upper()}",
            title=name,
            description="Dependency test issue.",
            category=IssueCategory.PEDESTRIAN if subcategory == "blocked_crossing" else IssueCategory.ROAD,
            subcategory=subcategory,
            severity=severity,
            status=IssueStatus.PUBLISHED,
            is_public=True,
            city_id=database.city.id,
            ward_id=database.ward.id,
            jurisdiction_id=database.jurisdiction.id,
            department_id=database.departments["PEDESTRIAN"].id,
            location=f"SRID=4326;POINT({lon} {lat})",
            address_text="Test",
            first_reported_at=datetime.now(timezone.utc),
            confirmation_count=1,
            report_count=1,
            is_demo=True,
            attributes={},
        )
        db.add(issue)
        await db.flush()
        issues.append(issue)
        if edge_key:
            db.add(
                IssueEdgeLink(
                    issue_id=issue.id,
                    edge_id=edges[edge_key].id,
                    match_status=EdgeIssueMatchStatus.CONFIRMED,
                    confidence=0.9,
                    distance_m=2.0,
                )
            )
    await db.commit()
    for issue in issues:
        await db.refresh(issue)
    return {"nodes": nodes, "edges": edges, "issues": issues}


async def test_simulation_isolation_dependency_and_budget(
    client: AsyncClient, db, database
) -> None:
    fixture = await _seed_two_barrier_fixture(db, database)
    first, second, decoy = fixture["issues"]
    await login(client, "admin@example.com")

    candidates = []
    for issue, action, cost in [
        (first, "Repair first crossing", 60.0),
        (second, "Repair second crossing", 50.0),
        (decoy, "Unrelated expensive road rebuild", 150.0),
    ]:
        response = await client.post(
            "/api/v1/authority/repair-candidates",
            json={
                "issue_id": str(issue.id),
                "action": action,
                "estimated_cost": cost,
                "cost_source": "OFFICER_ESTIMATE",
                "currency": "INR",
            },
        )
        assert response.status_code == 201, response.text
        candidates.append(response.json())
    first_c, second_c, decoy_c = candidates

    # Simulation: individually no connectivity improvement, combined yes.
    simulation = await client.post(
        "/api/v1/authority/simulations",
        json={
            "name": "Dependency simulation",
            "candidate_ids": [first_c["id"], second_c["id"]],
            "profiles": ["GENERAL", "WHEELCHAIR"],
        },
    )
    assert simulation.status_code == 201, simulation.text
    metrics = simulation.json()["metrics"]
    individual_sum = sum(
        item["benefit_score"] for item in metrics["individual_candidates"].values()
    )
    assert metrics["benefit_score"] > individual_sum
    assert metrics["dependencies"]
    assert metrics["dependencies"][0]["type"] == "synergy"

    # Operational graph and issue records were not modified.
    edge = await db.get(GraphEdge, fixture["edges"]["o-m"].id)
    assert edge.condition == EdgeCondition.POOR
    issue = await db.get(Issue, first.id)
    assert issue.status == IssueStatus.PUBLISHED

    # Budget plan: decoy severity-first consumes budget without benefit;
    # dependency-aware exact selection repairs both barriers.
    plan = await client.post(
        "/api/v1/authority/repair-plans",
        json={
            "name": "Dependency-aware plan",
            "budget": 150,
            "candidate_ids": [first_c["id"], second_c["id"], decoy_c["id"]],
            "profiles": ["GENERAL", "WHEELCHAIR"],
        },
    )
    assert plan.status_code == 201, plan.text
    plan_body = plan.json()
    selected = {item["candidate_id"] for item in plan_body["items"]}
    assert selected == {first_c["id"], second_c["id"]}
    assert plan_body["total_estimated_cost"] == 110.0
    assert plan_body["remaining_budget"] == 40.0
    assert plan_body["metrics"]["benefit_score"] > 0
    severity_first = set(plan_body["baselines"]["severity_first"]["selected_candidate_ids"])
    assert decoy_c["id"] in severity_first
    assert plan_body["baselines"]["severity_first"]["metrics"]["benefit_score"] == 0
    assert "OPTIMAL" in plan_body["solver_status"]


async def test_missing_costs_are_excluded_without_fabrication(
    client: AsyncClient, db, database
) -> None:
    issue = await make_public_issue(db, database)
    await login(client, "admin@example.com")
    candidate = await client.post(
        "/api/v1/authority/repair-candidates",
        json={"issue_id": str(issue.id), "action": "Inspect and repair surface"},
    )
    assert candidate.status_code == 201, candidate.text
    plan = await client.post(
        "/api/v1/authority/repair-plans",
        json={
            "name": "No cost plan",
            "budget": 1000,
            "candidate_ids": [candidate.json()["id"]],
            "profiles": ["GENERAL"],
        },
    )
    assert plan.status_code == 422
    assert plan.json()["error"]["code"] == "NO_COSTED_CANDIDATES"


async def test_notifications_and_audit_history(
    client: AsyncClient, second_client: AsyncClient, db, database
) -> None:
    issue = await make_public_issue(
        db,
        database,
        category=IssueCategory.PEDESTRIAN,
        subcategory="blocked_crossing",
        department_id=database.departments["PEDESTRIAN"].id,
    )
    await login(client, "admin@example.com")
    assigned = await client.post(
        f"/api/v1/authority/issues/{issue.id}/assign",
        json={"officer_id": str(database.officers["officer"].id)},
    )
    assert assigned.status_code == 200, assigned.text

    await login(second_client, "officer@example.com")
    unread = await second_client.get("/api/v1/notifications/unread-count")
    assert unread.status_code == 200
    assert unread.json()["unread"] >= 1
    notifications = await second_client.get("/api/v1/notifications?unread_only=true")
    assert notifications.status_code == 200, notifications.text
    notification_id = notifications.json()["items"][0]["id"]
    read = await second_client.post(f"/api/v1/notifications/{notification_id}/read")
    assert read.status_code == 200
    assert read.json()["read_at"] is not None

    await login(client, "platform@example.com")
    audit = await client.get("/api/v1/admin/audit-logs?action=ISSUE_ASSIGNED")
    assert audit.status_code == 200
    assert audit.json()["pagination"]["total"] >= 1


async def test_government_adapters_and_documents(
    client: AsyncClient, db, database
) -> None:
    issue = await make_public_issue(db, database)
    await login(client, "admin@example.com")

    document = await client.post(
        f"/api/v1/authority/issues/{issue.id}/external-submissions",
        json={"channel": "COMPLAINT_DOCUMENT"},
    )
    assert document.status_code == 201, document.text
    assert document.json()["status"] == "READY_FOR_SUBMISSION"
    assert "not" in document.json()["payload"]["note"].lower()

    pdf = await client.get(f"/api/v1/authority/issues/{issue.id}/complaint-document")
    assert pdf.status_code == 200, pdf.text
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")

    external = await client.post(
        f"/api/v1/authority/issues/{issue.id}/external-submissions",
        json={"channel": "EXTERNAL_CHANNEL"},
    )
    assert external.status_code == 409
    assert external.json()["error"]["code"] == "EXTERNAL_SUBMISSION_DISABLED"

    manual_submit = await client.patch(
        f"/api/v1/authority/external-submissions/{document.json()['id']}",
        json={"status": "SUBMITTED", "external_reference": "FAKE-123"},
    )
    assert manual_submit.status_code == 422
    acknowledged = await client.patch(
        f"/api/v1/authority/external-submissions/{document.json()['id']}",
        json={"status": "ACKNOWLEDGED", "external_reference": "ACK-1"},
    )
    assert acknowledged.status_code == 200, acknowledged.text
    assert acknowledged.json()["status"] == "ACKNOWLEDGED"


async def test_analytics_separates_demo_data(client: AsyncClient, db, database) -> None:
    real_issue = await make_public_issue(db, database, title="Real analytics issue")
    demo_issue = await make_public_issue(db, database, title="Demo analytics issue")
    demo_issue.is_demo = True
    await db.commit()

    await login(client, "admin@example.com")
    real = await client.get("/api/v1/analytics/summary")
    assert real.status_code == 200, real.text
    body = real.json()
    assert body["meta"]["data_scope"] == "REAL_RECORDS_ONLY"
    assert body["totals"]["issues"] == 1
    assert body["meta"]["demo_issue_count_in_scope"] == 1

    with_demo = await client.get("/api/v1/analytics/summary?include_demo=true")
    assert with_demo.status_code == 200
    assert with_demo.json()["totals"]["issues"] == 2
    assert with_demo.json()["meta"]["data_scope"] == "INCLUDES_SYNTHETIC_DEMO"

    departments = await client.get("/api/v1/analytics/departments")
    assert departments.status_code == 200
    hotspots = await client.get("/api/v1/analytics/hotspots")
    assert hotspots.status_code == 200


async def test_sla_summary_progress_evidence_and_request_info(
    client: AsyncClient, second_client: AsyncClient, db, database
) -> None:
    graph, issue = await _prepare_in_progress(client, second_client, db, database, title="SLA workflow issue")
    progress = await second_client.post(
        f"/api/v1/authority/issues/{issue.id}/progress-evidence",
        files={"file": ("progress.png", png_bytes(), "image/png")},
        data={"note": "Half of the crossing has been cleared"},
    )
    assert progress.status_code == 200, progress.text
    assert progress.json()["verification_event_id"]
    current = await second_client.get(f"/api/v1/authority/issues/{issue.id}")
    assert current.json()["status"] == "IN_PROGRESS"

    request_info = await second_client.post(
        f"/api/v1/authority/issues/{issue.id}/request-info",
        json={"message": "Please add a daylight photograph of the crossing."},
    )
    assert request_info.status_code == 200, request_info.text

    await db.execute(
        update(IssueAssignment).values(
            sla_due_at=datetime.now(timezone.utc) - timedelta(days=1)
        )
    )
    await db.commit()
    await login(client, "admin@example.com")
    sla = await client.get("/api/v1/authority/sla-summary")
    assert sla.status_code == 200, sla.text
    assert sla.json()["overdue_assignments"] >= 1


async def test_manual_merge_and_unmerge_report(client: AsyncClient, db, database) -> None:
    from tests.factories import make_report

    issue = await make_public_issue(db, database, title="Merge target issue")
    report = await make_report(db, citizen_id=database.users["citizen"].id, base=database)
    await login(client, "admin@example.com")
    linked = await client.post(
        f"/api/v1/authority/issues/{issue.id}/link-report",
        json={"report_id": str(report.id), "link_type": "EVIDENCE", "notes": "Manual merge"},
    )
    assert linked.status_code == 200, linked.text
    detail = await client.get(f"/api/v1/authority/issues/{issue.id}")
    assert detail.json()["report_count"] == 2
    unlinked = await client.delete(
        f"/api/v1/authority/issues/{issue.id}/link-report/{report.id}?reason=Wrongly%20merged"
    )
    assert unlinked.status_code == 200, unlinked.text
    after = await client.get(f"/api/v1/authority/issues/{issue.id}")
    assert after.json()["report_count"] == 1


async def test_verification_broker_failure_remains_visible(db, database, monkeypatch) -> None:
    from app.core.config import get_settings
    from app.models.enums import VerificationOutcome, VerificationType
    from app.models.reporting import VerificationEvent
    from app.workers.celery_app import celery_app
    from app.workers.dispatch import dispatch_verification_task
    from tests.factories import make_public_issue

    issue = await make_public_issue(db=db, base=database)
    event = VerificationEvent(
        issue_id=issue.id, verification_type=VerificationType.AI_COMPARISON,
        outcome=VerificationOutcome.PENDING,
    )
    db.add(event)
    await db.commit()
    settings = get_settings()
    monkeypatch.setattr(settings, "task_dispatch", "celery")
    monkeypatch.setattr(settings, "environment", "production")

    def unavailable(*args, **kwargs):
        raise ConnectionError("broker unavailable")

    monkeypatch.setattr(celery_app, "send_task", unavailable)
    await dispatch_verification_task(event.id)
    await db.refresh(event)
    assert event.ai_output["error_code"] == "AI_DISPATCH_FAILED"
    assert event.outcome == VerificationOutcome.PENDING
