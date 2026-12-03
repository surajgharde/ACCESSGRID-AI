"""Private media upload, ownership and publication workflow."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.deps import Principal
from app.core.errors import ForbiddenError, NotFoundError, ValidationError
from app.models.enums import PublicMediaStatus, RedactionStatus, ReportStatus
from app.models.reporting import Report, ReportMedia
from app.services.audit import record_audit
from app.services.storage import (
    get_storage,
    make_storage_key,
    sniff_and_validate,
)

MAX_MEDIA_PER_REPORT = 6
EDITABLE_REPORT_STATUSES = {
    ReportStatus.DRAFT,
    ReportStatus.AI_FAILED,
    ReportStatus.PENDING_CITIZEN_CONFIRMATION,
}


async def _owned_report(db: AsyncSession, report_id: uuid.UUID, principal: Principal) -> Report:
    report = await db.get(Report, report_id)
    if report is None or report.citizen_id != principal.id:
        raise NotFoundError("Report not found")
    return report


async def upload_report_media(
    db: AsyncSession,
    *,
    principal: Principal,
    report_id: uuid.UUID,
    data: bytes,
    declared_mime: str | None,
    original_filename: str | None,
    request_id: str | None,
    ip_hash: str | None,
) -> ReportMedia:
    settings = get_settings()
    report = await _owned_report(db, report_id, principal)
    if report.status not in EDITABLE_REPORT_STATUSES:
        raise ValidationError(
            "Media can no longer be added to this report", code="REPORT_NOT_EDITABLE"
        )
    count = await db.scalar(
        select(func.count(ReportMedia.id)).where(ReportMedia.report_id == report_id)
    )
    if (count or 0) >= MAX_MEDIA_PER_REPORT:
        raise ValidationError(
            f"A report may contain at most {MAX_MEDIA_PER_REPORT} media files",
            code="MEDIA_LIMIT_REACHED",
        )
    validated = sniff_and_validate(data, declared_mime, settings)
    key = make_storage_key(report_id, validated.extension)
    storage = get_storage()
    await storage.put(key, validated.data, validated.mime_type, public=False)
    media = ReportMedia(
        report_id=report_id,
        uploader_id=principal.id,
        media_type=validated.media_type,
        mime_type=validated.mime_type,
        original_filename=(original_filename or "")[:255] or None,
        storage_key=key,
        size_bytes=len(validated.data),
        sha256=validated.sha256,
        perceptual_hash=validated.perceptual_hash,
        media_metadata={
            "width": validated.width,
            "height": validated.height,
            "storage_backend": settings.storage_backend,
        },
        public_status=PublicMediaStatus.PRIVATE,
        redaction_status=RedactionStatus.UNCERTAIN
        if validated.media_type.value != "AUDIO"
        else RedactionStatus.NOT_REQUIRED,
    )
    db.add(media)
    await record_audit(
        db,
        action="MEDIA_UPLOADED",
        entity_type="report_media",
        entity_id=media.id,
        actor_user_id=principal.id,
        after={
            "report_id": str(report_id),
            "mime_type": validated.mime_type,
            "size_bytes": len(validated.data),
        },
        request_id=request_id,
        ip_hash=ip_hash,
    )
    await db.commit()
    await db.refresh(media)
    return media


async def attach_media_ids(
    db: AsyncSession,
    *,
    report: Report,
    media_ids: list[uuid.UUID],
    principal: Principal,
) -> None:
    if not media_ids:
        return
    if len(media_ids) > MAX_MEDIA_PER_REPORT:
        raise ValidationError(
            f"A report may contain at most {MAX_MEDIA_PER_REPORT} media files",
            code="MEDIA_LIMIT_REACHED",
        )
    result = await db.execute(select(ReportMedia).where(ReportMedia.id.in_(media_ids)))
    media_items = list(result.scalars().all())
    if len(media_items) != len(set(media_ids)):
        raise NotFoundError("One or more media items were not found")
    for media in media_items:
        if media.uploader_id != principal.id:
            raise ForbiddenError("You do not own this media")
        if media.report_id not in (None, report.id):
            raise ValidationError("Media is already attached to another report")
        media.report_id = report.id


async def list_report_media(db: AsyncSession, report_id: uuid.UUID) -> list[ReportMedia]:
    result = await db.execute(
        select(ReportMedia)
        .where(ReportMedia.report_id == report_id)
        .order_by(ReportMedia.created_at)
    )
    return list(result.scalars().all())


async def get_media_authorized(
    db: AsyncSession,
    media_id: uuid.UUID,
    principal: Principal | None,
    *,
    for_public_evidence: bool = False,
) -> ReportMedia:
    media = await db.get(ReportMedia, media_id)
    if media is None:
        raise NotFoundError("Media not found")
    if media.public_status == PublicMediaStatus.APPROVED and (
        for_public_evidence or principal is None
    ):
        return media
    if principal is None:
        raise NotFoundError("Media not found")
    if media.uploader_id == principal.id:
        return media
    if principal.is_platform_admin:
        return media
    if principal.is_staff and media.report_id is not None:
        report = await db.get(Report, media.report_id)
        if report is not None and report.city_id is not None and report.city_id == principal.city_id:
            return media
    raise NotFoundError("Media not found")


async def media_signed_url(
    db: AsyncSession,
    media: ReportMedia,
    *,
    public: bool,
) -> tuple[str, int]:
    settings = get_settings()
    storage = get_storage()
    if public:
        if media.public_status != PublicMediaStatus.APPROVED or not media.public_key:
            raise ForbiddenError("Media is not approved for public viewing")
        ttl = settings.presigned_url_ttl_seconds
        url = await storage.presigned_get_url(media.public_key, public=True, expires_in=ttl)
        return url, ttl
    ttl = settings.presigned_url_ttl_seconds
    url = await storage.presigned_get_url(
        media.storage_key, public=False, expires_in=ttl, download_name=media.original_filename
    )
    return url, ttl


async def approve_media_publication(
    db: AsyncSession,
    media: ReportMedia,
    *,
    admin: Principal,
    approve: bool,
    note: str | None,
    request_id: str | None,
    ip_hash: str | None,
) -> ReportMedia:
    before = {
        "public_status": media.public_status.value,
        "redaction_status": media.redaction_status.value,
    }
    if not approve:
        media.public_status = PublicMediaStatus.REJECTED
        media.redaction_status = RedactionStatus.REJECTED
        media.moderation_note = note
        media.approved_by = admin.id
        await record_audit(
            db,
            action="MEDIA_REJECTED",
            entity_type="report_media",
            entity_id=media.id,
            actor_user_id=admin.id,
            before=before,
            after={"public_status": media.public_status.value},
            notes=note,
            request_id=request_id,
            ip_hash=ip_hash,
        )
        await db.commit()
        return media
    storage = get_storage()
    public_key = f"public/{media.storage_key}"
    await storage.copy_public(media.storage_key, public_key)
    media.public_key = public_key
    media.public_status = PublicMediaStatus.APPROVED
    media.redaction_status = RedactionStatus.APPLIED if note and "redacted" in note.lower() else media.redaction_status
    media.approved_by = admin.id
    media.moderation_note = note
    media.media_metadata = {
        **(media.media_metadata or {}),
        "publication_approved_at": datetime.now(timezone.utc).isoformat(),
    }
    await record_audit(
        db,
        action="MEDIA_APPROVED",
        entity_type="report_media",
        entity_id=media.id,
        actor_user_id=admin.id,
        before=before,
        after={"public_status": media.public_status.value, "public_key": public_key},
        notes=note,
        request_id=request_id,
        ip_hash=ip_hash,
    )
    await db.commit()
    await db.refresh(media)
    return media


async def replace_with_redacted_copy(
    db: AsyncSession,
    *,
    media: ReportMedia,
    admin: Principal,
    data: bytes,
    declared_mime: str | None,
    note: str | None,
) -> ReportMedia:
    """Allow an administrator to upload a manually redacted replacement.

    ACCESSGRID does not perform automated face/plate redaction; this explicit
    human step is required before uncertain media can be published.
    """
    settings = get_settings()
    validated = sniff_and_validate(data, declared_mime, settings)
    storage = get_storage()
    new_key = make_storage_key(media.report_id, validated.extension, kind="redacted")
    await storage.put(new_key, validated.data, validated.mime_type, public=False)
    media.storage_key = new_key
    media.mime_type = validated.mime_type
    media.size_bytes = len(validated.data)
    media.sha256 = validated.sha256
    media.redaction_status = RedactionStatus.APPLIED
    media.media_metadata = {
        **(media.media_metadata or {}),
        "redacted_by": str(admin.id),
        "redaction_note": note,
    }
    await db.commit()
    await db.refresh(media)
    return media
