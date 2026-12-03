"""Media access endpoints. Raw media always requires authorisation."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Principal, get_optional_principal
from app.core.errors import NotFoundError, UnauthorizedError
from app.db.session import get_db
from app.models.enums import PublicMediaStatus
from app.models.reporting import ReportMedia
from app.schemas.reports import MediaOut, MediaSignedUrlOut
from app.services import media as media_service

router = APIRouter(prefix="/media", tags=["media"])


@router.get("/{media_id}", response_model=MediaOut)
async def get_media_metadata(
    media_id: uuid.UUID,
    principal: Principal | None = Depends(get_optional_principal),
    db: AsyncSession = Depends(get_db),
) -> MediaOut:
    media = await db.get(ReportMedia, media_id)
    if media is None:
        raise NotFoundError("Media not found")
    if media.public_status != PublicMediaStatus.APPROVED:
        if principal is None:
            raise NotFoundError("Media not found")
        media = await media_service.get_media_authorized(db, media_id, principal)
    return MediaOut.model_validate(media)


@router.get("/{media_id}/url", response_model=MediaSignedUrlOut)
async def get_media_url(
    media_id: uuid.UUID,
    public: bool = Query(False, description="Request an approved public-media URL"),
    principal: Principal | None = Depends(get_optional_principal),
    db: AsyncSession = Depends(get_db),
) -> MediaSignedUrlOut:
    if public:
        media = await media_service.get_media_authorized(
            db, media_id, None, for_public_evidence=True
        )
        url, ttl = await media_service.media_signed_url(db, media, public=True)
        return MediaSignedUrlOut(media_id=media.id, url=url, expires_in=ttl, public=True)
    if principal is None:
        raise UnauthorizedError("Authentication required for private media")
    media = await media_service.get_media_authorized(db, media_id, principal)
    url, ttl = await media_service.media_signed_url(db, media, public=False)
    return MediaSignedUrlOut(media_id=media.id, url=url, expires_in=ttl, public=False)
