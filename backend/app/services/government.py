"""Government submission adapters and official complaint documents.

Critical separation: an internal assignment or an exported document is never a
successful submission to a real government system. Only a verified external
adapter can mark an external submission as SUBMITTED.
"""

from __future__ import annotations

import io
import logging
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
from html import escape

import httpx
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.deps import Principal
from app.core.errors import ExternalSubmissionDisabledError, NotFoundError, ValidationError
from app.models.enums import (
    ExternalSubmissionStatus,
    GovernmentChannel,
    IssueStatus,
    PublicMediaStatus,
)
from app.models.government import City, Department, Jurisdiction, Ward
from app.models.reporting import (
    AIAnalysisRun,
    ExternalSubmission,
    Issue,
    IssueReportLink,
    Report,
    ReportMedia,
)
from app.services.audit import record_audit

logger = logging.getLogger(__name__)


@dataclass
class AdapterOutcome:
    status: ExternalSubmissionStatus
    external_reference: str | None
    payload: dict
    message: str


class GovernmentSubmissionAdapter(ABC):
    channel: GovernmentChannel

    @abstractmethod
    async def prepare(self, db: AsyncSession, issue: Issue, actor: Principal) -> AdapterOutcome:
        ...


class InternalAuthorityPortalAdapter(GovernmentSubmissionAdapter):
    channel = GovernmentChannel.INTERNAL_PORTAL

    async def prepare(self, db: AsyncSession, issue: Issue, actor: Principal) -> AdapterOutcome:
        reference = f"INTERNAL-{issue.public_reference}"
        return AdapterOutcome(
            status=ExternalSubmissionStatus.READY_FOR_SUBMISSION,
            external_reference=reference,
            payload={
                "mode": "INTERNAL_PORTAL",
                "issue_id": str(issue.id),
                "issue_reference": issue.public_reference,
                "note": "Ready inside the municipal authority dashboard. Not sent to any external system.",
                "prepared_by": str(actor.id),
                "prepared_at": datetime.now(timezone.utc).isoformat(),
            },
            message=(
                "Prepared for the internal municipal authority dashboard. "
                "This is not an external government submission."
            ),
        )


class ComplaintDocumentAdapter(GovernmentSubmissionAdapter):
    channel = GovernmentChannel.COMPLAINT_DOCUMENT

    async def prepare(self, db: AsyncSession, issue: Issue, actor: Principal) -> AdapterOutcome:
        reference = f"DOC-{issue.public_reference}"
        return AdapterOutcome(
            status=ExternalSubmissionStatus.READY_FOR_SUBMISSION,
            external_reference=reference,
            payload={
                "mode": "COMPLAINT_DOCUMENT",
                "issue_id": str(issue.id),
                "issue_reference": issue.public_reference,
                "note": "Downloadable complaint document. It is not proof of official submission.",
                "prepared_by": str(actor.id),
                "prepared_at": datetime.now(timezone.utc).isoformat(),
            },
            message=(
                "Complaint document is available for download. Exporting a document does not submit it "
                "to a government system."
            ),
        )


class ConfigurableExternalAdapter(GovernmentSubmissionAdapter):
    channel = GovernmentChannel.EXTERNAL_CHANNEL

    async def prepare(self, db: AsyncSession, issue: Issue, actor: Principal) -> AdapterOutcome:
        settings = get_settings()
        if not settings.government_external_adapter_enabled:
            raise ExternalSubmissionDisabledError(
                "External government submission is disabled: no verified official channel, "
                "authorization mechanism or response contract is configured."
            )
        if not settings.government_external_adapter_url or not settings.government_external_adapter_token:
            raise ExternalSubmissionDisabledError(
                "External adapter configuration is incomplete; refusing to guess an endpoint."
            )
        payload = await build_submission_payload(db, issue)
        payload["contract"] = settings.government_external_adapter_contract
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.post(
                    settings.government_external_adapter_url,
                    json=payload,
                    headers={
                        "Authorization": f"Bearer {settings.government_external_adapter_token}",
                        "Content-Type": "application/json",
                    },
                )
            body = {}
            try:
                body = response.json()
            except ValueError:
                body = {"raw": response.text[:1000]}
            if 200 <= response.status_code < 300:
                return AdapterOutcome(
                    status=ExternalSubmissionStatus.SUBMITTED,
                    external_reference=str(body.get("reference") or body.get("acknowledgement_id") or "")[:200] or None,
                    payload={"request": payload, "response": body},
                    message="A configured external adapter returned a successful response.",
                )
            return AdapterOutcome(
                status=ExternalSubmissionStatus.FAILED,
                external_reference=None,
                payload={"request": payload, "response": body},
                message=f"Configured adapter returned HTTP {response.status_code}.",
            )
        except httpx.HTTPError as exc:
            return AdapterOutcome(
                status=ExternalSubmissionStatus.FAILED,
                external_reference=None,
                payload={"request": payload, "error": str(exc)[:1000]},
                message="Configured external adapter could not be reached.",
            )


ADAPTERS: dict[GovernmentChannel, GovernmentSubmissionAdapter] = {
    GovernmentChannel.INTERNAL_PORTAL: InternalAuthorityPortalAdapter(),
    GovernmentChannel.COMPLAINT_DOCUMENT: ComplaintDocumentAdapter(),
    GovernmentChannel.EXTERNAL_CHANNEL: ConfigurableExternalAdapter(),
}


async def build_submission_payload(db: AsyncSession, issue: Issue) -> dict:
    city_name = await db.scalar(select(City.name).where(City.id == issue.city_id))
    ward_name = await db.scalar(select(Ward.name).where(Ward.id == issue.ward_id)) if issue.ward_id else None
    jurisdiction_name = (
        await db.scalar(select(Jurisdiction.name).where(Jurisdiction.id == issue.jurisdiction_id))
        if issue.jurisdiction_id
        else None
    )
    department = (
        await db.get(Department, issue.department_id) if issue.department_id else None
    )
    media = (
        await db.execute(
            select(ReportMedia)
            .join(IssueReportLink, IssueReportLink.report_id == ReportMedia.report_id)
            .where(
                IssueReportLink.issue_id == issue.id,
                ReportMedia.public_status == PublicMediaStatus.APPROVED,
            )
        )
    ).scalars().all()
    mobility_summary = "Mobility impact is not available for this issue."
    try:
        from app.routing.impact import compute_issue_mobility_impact
        from app.models.enums import MobilityType

        impact = await compute_issue_mobility_impact(
            db, issue, profiles=[MobilityType.GENERAL, MobilityType.WHEELCHAIR]
        )
        if impact.get("available"):
            lines = []
            for profile, metrics in impact.get("profiles", {}).items():
                lines.append(
                    f"{profile}: reachable destinations after={metrics.get('reachable_destinations_after')}, "
                    f"modelled affected O-D pairs={metrics.get('modelled_affected_od_pairs')}, "
                    f"maximum modelled detour={metrics.get('maximum_detour_m')} m"
                )
            mobility_summary = (
                "SIMULATED GRAPH MODEL — not population counts. " + "; ".join(lines) + ". "
                "Assumptions: " + " ".join(impact.get("assumptions", []))
            )
        else:
            mobility_summary = f"Unavailable: {impact.get('reason')}"
    except Exception:  # noqa: BLE001 - graph data may be incomplete
        mobility_summary = "Mobility impact could not be computed for this issue."
    return {
        "complaint_reference": issue.public_reference,
        "title": issue.title,
        "citizen_approved_description": issue.description,
        "category": issue.category.value,
        "subcategory": issue.subcategory,
        "severity": issue.severity.value,
        "status": issue.status.value,
        "location": issue.address_text,
        "city": city_name,
        "ward": ward_name,
        "jurisdiction": jurisdiction_name,
        "responsible_department": department.name if department else None,
        "approved_evidence": [
            {"media_id": str(item.id), "type": item.media_type.value, "mime_type": item.mime_type}
            for item in media
        ],
        "mobility_impact": mobility_summary,
        "source_backed_recommendation": await _source_backed_recommendation(db, issue),
        "prepared_at": datetime.now(timezone.utc).isoformat(),
        "disclaimer": "Internal ACCESSGRID record. Not proof of submission to a government department.",
    }


async def _source_backed_recommendation(db: AsyncSession, issue: Issue) -> str:
    row = (
        await db.execute(
            select(AIAnalysisRun)
            .join(Report, Report.id == AIAnalysisRun.report_id)
            .join(IssueReportLink, IssueReportLink.report_id == Report.id)
            .where(
                IssueReportLink.issue_id == issue.id,
                AIAnalysisRun.structured_output.is_not(None),
            )
            .order_by(AIAnalysisRun.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if row is None:
        return "No verified source-backed recommendation is available."
    citations = ((row.structured_output or {}).get("meta") or {}).get("rag", {}).get("citations", [])
    if not citations:
        return "No verified source-backed recommendation is available."
    titles = "; ".join(
        f"{item.get('title')} ({item.get('source_url')})" for item in citations[:3]
    )
    return f"Referenced civic sources: {titles}"


async def create_external_submission(
    db: AsyncSession,
    *,
    issue: Issue,
    channel: GovernmentChannel,
    actor: Principal,
    request_id: str | None = None,
    ip_hash: str | None = None,
) -> ExternalSubmission:
    adapter = ADAPTERS.get(channel)
    if adapter is None:
        raise ValidationError("Unknown government submission channel", code="UNKNOWN_ADAPTER")
    if issue.status not in {
        IssueStatus.PUBLISHED,
        IssueStatus.ASSIGNED,
        IssueStatus.ACKNOWLEDGED,
        IssueStatus.IN_PROGRESS,
        IssueStatus.REOPENED,
        IssueStatus.RESOLVED,
    }:
        raise ValidationError(
            "Only a published/moderated issue can be prepared for official channels",
            code="ISSUE_NOT_PREPARED_FOR_SUBMISSION",
        )
    outcome = await adapter.prepare(db, issue, actor)
    submission = ExternalSubmission(
        issue_id=issue.id,
        channel=channel.value,
        status=outcome.status,
        external_reference=outcome.external_reference,
        payload=outcome.payload,
        error_message=None if outcome.status != ExternalSubmissionStatus.FAILED else outcome.message,
        submitted_at=datetime.now(timezone.utc)
        if outcome.status == ExternalSubmissionStatus.SUBMITTED
        else None,
    )
    db.add(submission)
    await record_audit(
        db,
        action="EXTERNAL_SUBMISSION_PREPARED",
        entity_type="external_submission",
        entity_id=submission.id,
        actor_user_id=actor.id,
        after={
            "issue_id": str(issue.id),
            "channel": channel.value,
            "status": outcome.status.value,
            "message": outcome.message,
        },
        request_id=request_id,
        ip_hash=ip_hash,
    )
    await db.commit()
    await db.refresh(submission)
    return submission


def build_complaint_pdf(db_data: dict) -> bytes:
    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"ACCESSGRID complaint {db_data.get('complaint_reference')}",
        author="ACCESSGRID AI",
    )
    styles = getSampleStyleSheet()
    small = styles["BodyText"]
    story = []
    story.append(Paragraph("ACCESSGRID AI — INTERNAL COMPLAINT DOCUMENT", styles["Title"]))
    story.append(
        Paragraph(
            "This document is an internal record generated by ACCESSGRID AI. "
            "It is NOT proof of submission to a government system and is not an official government document.",
            small,
        )
    )
    story.append(Spacer(1, 6 * mm))
    rows = [
        ["Complaint reference", db_data.get("complaint_reference", "")],
        ["Public title", db_data.get("title", "")],
        ["Category", f"{db_data.get('category')} / {db_data.get('subcategory') or '—'}"],
        ["Severity", str(db_data.get("severity"))],
        ["Status", str(db_data.get("status"))],
        ["Location", db_data.get("location") or "Location coordinates on file"],
        ["City / ward / jurisdiction", " / ".join(
            filter(None, [db_data.get("city"), db_data.get("ward"), db_data.get("jurisdiction")])
        )],
        ["Responsible department", db_data.get("responsible_department") or "Manual review required"],
        ["First reported", db_data.get("first_reported_at", "")],
        ["Approved evidence", ", ".join(
            f"{item.get('type')} {item.get('media_id')}" for item in db_data.get("approved_evidence", [])
        ) or "No approved public media"],
    ]
    table = Table(rows, colWidths=[45 * mm, 115 * mm])
    table.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.5, colors.grey),
                ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.lightgrey),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("BACKGROUND", (0, 0), (0, -1), colors.whitesmoke),
            ]
        )
    )
    story.append(table)
    story.append(Spacer(1, 6 * mm))
    story.append(Paragraph("Citizen-approved description", styles["Heading3"]))
    story.append(Paragraph(escape(db_data.get("citizen_approved_description", "")), styles["BodyText"]))
    story.append(Spacer(1, 4 * mm))
    story.append(Paragraph("Source-backed recommendation", styles["Heading3"]))
    story.append(Paragraph(escape(db_data.get("source_backed_recommendation", "Not available")), styles["BodyText"]))
    story.append(Spacer(1, 4 * mm))
    story.append(Paragraph("Mobility impact", styles["Heading3"]))
    story.append(Paragraph(escape(str(db_data.get("mobility_impact", "Not available"))), styles["BodyText"]))
    story.append(Spacer(1, 4 * mm))
    story.append(
        Paragraph(
            "Administrative completion and verified physical accessibility are separate concepts. "
            "ACCESSGRID does not certify that a facility or route is accessible.",
            small,
        )
    )
    document.build(story)
    return buffer.getvalue()


async def complaint_document_bytes(db: AsyncSession, issue: Issue) -> tuple[bytes, str]:
    payload = await build_submission_payload(db, issue)
    payload["first_reported_at"] = issue.first_reported_at.isoformat()
    pdf = build_complaint_pdf(payload)
    return pdf, f"accessgrid-complaint-{issue.public_reference}.pdf"
