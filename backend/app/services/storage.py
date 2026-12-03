"""Object storage abstraction for private raw media and approved public media.

Production uses MinIO through the S3 API. An explicit in-memory backend exists
for automated tests and offline demos; it is never selected silently.
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from typing import Protocol
from urllib.parse import quote

import boto3
from botocore.client import Config
from botocore.exceptions import BotoCoreError, ClientError
from PIL import Image, UnidentifiedImageError

from app.core.config import Settings, get_settings
from app.core.errors import AppError, ValidationError
from app.models.enums import MediaType

logger = logging.getLogger(__name__)

MIME_EXTENSIONS = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "image/heic": "heic",
    "video/mp4": "mp4",
    "video/quicktime": "mov",
    "video/webm": "webm",
    "audio/mpeg": "mp3",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/ogg": "ogg",
    "audio/mp4": "m4a",
    "audio/webm": "webm",
}

PIL_FORMAT_TO_MIME = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
    "WEBP": "image/webp",
    "HEIF": "image/heic",
    "HEIC": "image/heic",
}


@dataclass(frozen=True)
class ValidatedUpload:
    data: bytes
    mime_type: str
    media_type: MediaType
    sha256: str
    extension: str
    width: int | None = None
    height: int | None = None
    perceptual_hash: str | None = None


@dataclass(frozen=True)
class StoredObject:
    bucket: str
    key: str


class ObjectStorage(Protocol):
    async def ensure_buckets(self) -> None: ...
    async def put(self, key: str, data: bytes, content_type: str, *, public: bool = False) -> StoredObject: ...
    async def copy_public(self, source_key: str, destination_key: str) -> StoredObject: ...
    async def get_bytes(self, key: str, *, public: bool = False) -> bytes: ...
    async def presigned_get_url(self, key: str, *, public: bool = False, expires_in: int | None = None, download_name: str | None = None) -> str: ...
    async def delete(self, key: str, *, public: bool = False) -> None: ...
    async def health_check(self) -> bool: ...


class S3ObjectStorage:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client = self._make_client(
            settings.s3_endpoint_url, use_ssl=settings.s3_use_ssl
        )
        # In Docker, the backend reaches MinIO at an internal service name while
        # browsers need a publicly reachable endpoint. A second client is only
        # used to sign URLs; uploads/downloads still use the internal client.
        public_endpoint = settings.s3_public_endpoint_url or settings.s3_endpoint_url
        if public_endpoint != settings.s3_endpoint_url:
            # The public endpoint may terminate TLS at a reverse proxy (for
            # example https://media.example.com) while the internal MinIO
            # connection stays on plain HTTP. Derive the signing client's
            # scheme from its own endpoint instead of reusing S3_USE_SSL.
            self._signing_client = self._make_client(
                public_endpoint,
                use_ssl=public_endpoint.lower().startswith("https://"),
            )
        else:
            self._signing_client = self._client

    def _make_client(self, endpoint_url: str, *, use_ssl: bool):
        return boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=self.settings.s3_access_key_id,
            aws_secret_access_key=self.settings.s3_secret_access_key,
            region_name=self.settings.s3_region,
            use_ssl=use_ssl,
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        )

    def _bucket(self, public: bool) -> str:
        return self.settings.s3_public_bucket if public else self.settings.s3_bucket

    async def ensure_buckets(self) -> None:
        def _ensure() -> None:
            for bucket in (self.settings.s3_bucket, self.settings.s3_public_bucket):
                try:
                    self._client.head_bucket(Bucket=bucket)
                except ClientError:
                    self._client.create_bucket(Bucket=bucket)

        # Compose may start the backend before MinIO is ready.  Retry briefly
        # instead of leaving the buckets uncreated for the process lifetime.
        for attempt in range(10):
            try:
                await asyncio.to_thread(_ensure)
                return
            except (BotoCoreError, ClientError) as exc:
                if attempt == 9:
                    logger.warning(
                        "object_storage_bucket_check_failed", extra={"error": str(exc)}
                    )
                    return
                await asyncio.sleep(2)

    async def put(
        self, key: str, data: bytes, content_type: str, *, public: bool = False
    ) -> StoredObject:
        bucket = self._bucket(public)

        def _put() -> None:
            self._client.put_object(
                Bucket=bucket,
                Key=key,
                Body=data,
                ContentType=content_type,
                Metadata={"uploaded-by": "accessgrid-ai"},
            )

        try:
            await asyncio.to_thread(_put)
        except (BotoCoreError, ClientError) as exc:
            raise AppError(
                "Could not store media",
                code="STORAGE_UNAVAILABLE",
                status_code=503,
                details={"reason": str(exc)},
            ) from exc
        return StoredObject(bucket=bucket, key=key)

    async def copy_public(self, source_key: str, destination_key: str) -> StoredObject:
        source = {"Bucket": self.settings.s3_bucket, "Key": source_key}
        destination_bucket = self.settings.s3_public_bucket

        def _copy() -> None:
            self._client.copy_object(
                Bucket=destination_bucket,
                Key=destination_key,
                CopySource=source,
                MetadataDirective="COPY",
            )

        try:
            await asyncio.to_thread(_copy)
        except (BotoCoreError, ClientError) as exc:
            raise AppError(
                "Could not publish approved media",
                code="STORAGE_UNAVAILABLE",
                status_code=503,
                details={"reason": str(exc)},
            ) from exc
        return StoredObject(bucket=destination_bucket, key=destination_key)

    async def get_bytes(self, key: str, *, public: bool = False) -> bytes:
        def _get() -> bytes:
            response = self._client.get_object(Bucket=self._bucket(public), Key=key)
            return response["Body"].read()

        try:
            return await asyncio.to_thread(_get)
        except (BotoCoreError, ClientError) as exc:
            raise AppError(
                "Media object is not available",
                code="MEDIA_NOT_AVAILABLE",
                status_code=404,
                details={"reason": str(exc)},
            ) from exc

    async def presigned_get_url(
        self,
        key: str,
        *,
        public: bool = False,
        expires_in: int | None = None,
        download_name: str | None = None,
    ) -> str:
        params: dict = {
            "Bucket": self._bucket(public),
            "Key": key,
        }
        if download_name:
            safe = quote(download_name)
            params["ResponseContentDisposition"] = f"attachment; filename*=UTF-8''{safe}"
        return await asyncio.to_thread(
            self._signing_client.generate_presigned_url,
            "get_object",
            Params=params,
            ExpiresIn=expires_in or self.settings.presigned_url_ttl_seconds,
        )

    async def delete(self, key: str, *, public: bool = False) -> None:
        try:
            await asyncio.to_thread(
                self._client.delete_object, Bucket=self._bucket(public), Key=key
            )
        except (BotoCoreError, ClientError):
            logger.warning("object_storage_delete_failed", extra={"key": key})

    async def health_check(self) -> bool:
        try:
            await asyncio.to_thread(
                self._client.head_bucket, Bucket=self.settings.s3_bucket
            )
            return True
        except (BotoCoreError, ClientError):
            return False


class MemoryObjectStorage:
    """Explicit test-only storage backend. Never selected implicitly."""

    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}
        self.copies: list[tuple[str, str]] = []

    async def ensure_buckets(self) -> None:
        return None

    async def put(
        self, key: str, data: bytes, content_type: str, *, public: bool = False
    ) -> StoredObject:
        self.objects[key] = (data, content_type)
        return StoredObject(bucket="memory-public" if public else "memory-private", key=key)

    async def copy_public(self, source_key: str, destination_key: str) -> StoredObject:
        data, mime = self.objects[source_key]
        self.objects[destination_key] = (data, mime)
        self.copies.append((source_key, destination_key))
        return StoredObject(bucket="memory-public", key=destination_key)

    async def get_bytes(self, key: str, *, public: bool = False) -> bytes:
        return self.objects[key][0]

    async def presigned_get_url(
        self,
        key: str,
        *,
        public: bool = False,
        expires_in: int | None = None,
        download_name: str | None = None,
    ) -> str:
        bucket = "public" if public else "private"
        return f"memory://{bucket}/{key}"

    async def delete(self, key: str, *, public: bool = False) -> None:
        self.objects.pop(key, None)

    async def health_check(self) -> bool:
        return True


@lru_cache
def get_storage() -> ObjectStorage:
    settings = get_settings()
    if settings.storage_backend == "memory":
        if settings.is_production:
            raise RuntimeError("Memory storage is not permitted in production")
        return MemoryObjectStorage()
    return S3ObjectStorage(settings)


def reset_storage_cache() -> None:
    get_storage.cache_clear()


def sniff_and_validate(upload_bytes: bytes, declared_mime: str | None, settings: Settings) -> ValidatedUpload:
    if not upload_bytes:
        raise ValidationError("Uploaded file is empty")
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(upload_bytes) > max_bytes:
        raise ValidationError(
            f"File exceeds the {settings.max_upload_mb} MB limit", code="FILE_TOO_LARGE"
        )
    mime = (declared_mime or "").split(";")[0].strip().lower()
    image_like = mime in settings.allowed_image_mimes or mime == ""
    if mime in settings.allowed_video_mimes:
        media_type = MediaType.VIDEO
    elif mime in settings.allowed_audio_mimes:
        media_type = MediaType.AUDIO
    elif image_like:
        media_type = MediaType.IMAGE
    else:
        raise ValidationError(
            "Unsupported media type", code="UNSUPPORTED_MEDIA_TYPE", details={"mime_type": mime}
        )

    width = height = None
    perceptual_hash = None
    if media_type == MediaType.IMAGE:
        try:
            with Image.open(io.BytesIO(upload_bytes)) as image:
                image.verify()
            with Image.open(io.BytesIO(upload_bytes)) as image:
                detected = PIL_FORMAT_TO_MIME.get((image.format or "").upper())
                if detected is None:
                    raise ValidationError("Unsupported image encoding")
                mime = detected
                width, height = image.size
                perceptual_hash = dhash(image)
        except ValidationError:
            raise
        except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
            raise ValidationError("Uploaded image is corrupt or unreadable") from exc
        if mime not in settings.allowed_image_mimes:
            raise ValidationError("Image format is not allowed", code="UNSUPPORTED_MEDIA_TYPE")
    elif mime not in settings.allowed_video_mimes | settings.allowed_audio_mimes:
        raise ValidationError("Unsupported media type", code="UNSUPPORTED_MEDIA_TYPE")

    return ValidatedUpload(
        data=upload_bytes,
        mime_type=mime,
        media_type=media_type,
        sha256=hashlib.sha256(upload_bytes).hexdigest(),
        extension=MIME_EXTENSIONS.get(mime, "bin"),
        width=width,
        height=height,
        perceptual_hash=perceptual_hash,
    )


def dhash(image: Image.Image, hash_size: int = 8) -> str:
    """Difference hash for near-duplicate media hints (not identification)."""
    small = image.convert("L").resize((hash_size + 1, hash_size))
    pixels = list(small.getdata())
    bits: list[str] = []
    for row in range(hash_size):
        for col in range(hash_size):
            left = pixels[row * (hash_size + 1) + col]
            right = pixels[row * (hash_size + 1) + col + 1]
            bits.append("1" if left > right else "0")
    return f"{int(''.join(bits), 2):016x}"


def hamming_distance_hex(a: str, b: str) -> int:
    return (int(a, 16) ^ int(b, 16)).bit_count()


def make_storage_key(report_id: uuid.UUID | None, extension: str, *, kind: str = "reports") -> str:
    """Server-generated object keys never include untrusted filenames."""
    folder = str(report_id) if report_id else "unattached"
    stamp = datetime.now(timezone.utc).strftime("%Y/%m")
    return f"{kind}/{stamp}/{folder}/{uuid.uuid4().hex}.{extension}"
