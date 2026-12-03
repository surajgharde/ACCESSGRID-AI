"""Object storage configuration tests that do not require a live MinIO."""

from __future__ import annotations

import pytest
from botocore.exceptions import ClientError

from app.core.config import Settings
from app.core.errors import ValidationError
from app.services.storage import S3ObjectStorage, sniff_and_validate


def _settings(**overrides) -> Settings:
    values = {
        "environment": "test",
        "storage_backend": "minio",
        "s3_endpoint_url": "http://minio:9000",
        "s3_public_endpoint_url": "https://media.example.test",
        "s3_access_key_id": "test-access-key",
        "s3_secret_access_key": "test-secret-key",
        "s3_region": "us-east-1",
        "s3_use_ssl": False,
    }
    values.update(overrides)
    return Settings(**values)


def test_public_signing_client_derives_https_from_public_endpoint() -> None:
    storage = S3ObjectStorage(_settings())

    assert storage._client.meta.endpoint_url == "http://minio:9000"
    assert storage._signing_client.meta.endpoint_url == "https://media.example.test"

    url = storage._signing_client.generate_presigned_url(
        "get_object",
        Params={"Bucket": "accessgrid-public", "Key": "public/example.jpg"},
        ExpiresIn=60,
    )
    assert url.startswith("https://media.example.test/accessgrid-public/")


def test_internal_and_public_clients_can_share_the_same_endpoint() -> None:
    storage = S3ObjectStorage(
        _settings(
            s3_endpoint_url="http://minio:9000",
            s3_public_endpoint_url="http://minio:9000",
        )
    )

    assert storage._signing_client is storage._client


@pytest.mark.asyncio
async def test_ensure_buckets_retries_while_minio_starts(monkeypatch) -> None:
    storage = S3ObjectStorage(_settings())

    class FlakyClient:
        def __init__(self) -> None:
            self.create_calls = 0
            self.created: list[str] = []

        def head_bucket(self, *, Bucket: str) -> None:
            raise ClientError(
                {"Error": {"Code": "NoSuchBucket", "Message": "missing"}},
                "HeadBucket",
            )

        def create_bucket(self, *, Bucket: str) -> None:
            self.create_calls += 1
            if self.create_calls == 1:
                raise ClientError(
                    {"Error": {"Code": "ServiceUnavailable", "Message": "starting"}},
                    "CreateBucket",
                )
            self.created.append(Bucket)

    fake = FlakyClient()
    storage._client = fake

    async def no_sleep(_: float) -> None:
        return None

    monkeypatch.setattr("app.services.storage.asyncio.sleep", no_sleep)
    await storage.ensure_buckets()

    assert fake.created == ["accessgrid-private", "accessgrid-public"]


def test_corrupt_png_returns_a_validation_error_instead_of_500() -> None:
    settings = _settings()
    # Correct PNG signature, broken IDAT/CRC payload.  Pillow raises SyntaxError.
    corrupt_png = b"\x89PNG\r\n\x1a\n" + b"not-a-real-png"

    with pytest.raises(ValidationError, match="corrupt or unreadable"):
        sniff_and_validate(corrupt_png, "image/png", settings)
