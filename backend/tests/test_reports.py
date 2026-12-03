"""Report submission, AI pipeline, media privacy and duplicate tests."""

from __future__ import annotations

import io

from httpx import AsyncClient
from PIL import Image

from app.core.config import get_settings
from tests.factories import make_public_issue
from tests.utils import auth_headers, login, register

LOCATION = {"lat": 18.5101, "lon": 73.8102}


def png_bytes() -> bytes:
    image = Image.new("RGB", (48, 48), color=(120, 90, 30))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


async def _create_report(client: AsyncClient, description: str = "[TEST:pothole] Large pothole on the road") -> dict:
    response = await client.post(
        "/api/v1/reports",
        json={
            "description": description,
            "language": "en",
            "location": LOCATION,
            "address_text": "Test road, Pune",
            "gps_consent": True,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_full_report_to_published_issue(client: AsyncClient, database) -> None:
    token = await login(client, "citizen@example.com")
    report = await _create_report(client)

    upload = await client.post(
        f"/api/v1/reports/{report['id']}/media",
        files={"file": ("evidence.png", png_bytes(), "image/png")},
    )
    assert upload.status_code == 201, upload.text
    media_id = upload.json()["media"]["id"]
    assert upload.json()["media"]["public_status"] == "PRIVATE"

    submitted = await client.post(f"/api/v1/reports/{report['id']}/submit")
    assert submitted.status_code == 200, submitted.text
    body = submitted.json()
    assert body["status"] == "PENDING_CITIZEN_CONFIRMATION", body
    assert body["latest_analysis"]["status"] == "SUCCEEDED"
    assert body["latest_analysis"]["mode"] == "test"

    draft = await client.get(f"/api/v1/reports/{report['id']}/draft")
    assert draft.status_code == 200, draft.text
    draft_body = draft.json()
    assert draft_body["draft"]["observations"][0]["category"] == "ROAD"
    assert draft_body["draft"]["observations"][0]["subcategory"] == "pothole"
    assert any("deterministic" in note.lower() for note in draft_body["disclaimers"])

    corrected = await client.patch(
        f"/api/v1/reports/{report['id']}/draft",
        json={
            "observations": [
                {
                    "index": 0,
                    "title": "Citizen-corrected pothole title",
                    "severity": "HIGH",
                }
            ]
        },
    )
    assert corrected.status_code == 200, corrected.text
    assert corrected.json()["draft"]["observations"][0]["title"] == "Citizen-corrected pothole title"

    confirmed = await client.post(
        f"/api/v1/reports/{report['id']}/confirm",
        json={"accept": True, "note": "Confirmed after review"},
    )
    assert confirmed.status_code == 200, confirmed.text
    confirmation = confirmed.json()
    assert confirmation["issue"] is not None
    issue_id = confirmation["issue"]["id"]
    assert confirmation["issue"]["status"] == "PENDING_REVIEW"
    assert confirmation["report"]["status"] == "PENDING_REVIEW"

    hidden = await client.get(f"/api/v1/issues/{issue_id}")
    assert hidden.status_code == 404

    await login(client, "admin@example.com")
    authority = await client.get(f"/api/v1/authority/issues/{issue_id}")
    assert authority.status_code == 200, authority.text
    authority_body = authority.json()
    assert authority_body["status"] == "PENDING_REVIEW"
    assert str(media_id) not in {
        item["id"] for item in authority_body["public_media"]
    }

    approved = await client.post(
        f"/api/v1/moderation/issues/{issue_id}/decision",
        json={
            "approve": True,
            "reason": "Verified category and location for demo",
            "publish_media_ids": [media_id],
        },
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "PUBLISHED"
    assert approved.json()["published_media_ids"] == [media_id]

    public = await client.get(f"/api/v1/issues/{issue_id}")
    assert public.status_code == 200, public.text
    public_body = public.json()
    assert public_body["status"] == "PUBLISHED"
    assert public_body["public_media"]
    assert "reporter" not in public_body
    assert "internal_reporters" not in public_body
    assert "citizen_email" not in str(public_body)

    # Public media URL is accessible without a session.
    from httpx import ASGITransport, AsyncClient as NewClient
    from app.main import app

    async with NewClient(transport=ASGITransport(app=app), base_url="http://testserver") as anon:
        url_response = await anon.get(f"/api/v1/media/{media_id}/url?public=true")
        assert url_response.status_code == 200, url_response.text
        assert url_response.json()["public"] is True
        anonymous_issue = await anon.get(f"/api/v1/issues/{issue_id}")
        assert anonymous_issue.status_code == 200


async def test_duplicate_candidate_and_link(client: AsyncClient, db, database) -> None:
    existing = await make_public_issue(db=db, base=database)
    await login(client, "citizen@example.com")
    report = await _create_report(client)
    submitted = await client.post(f"/api/v1/reports/{report['id']}/submit")
    assert submitted.status_code == 200, submitted.text
    candidates = await client.get(f"/api/v1/reports/{report['id']}/duplicate-candidates")
    assert candidates.status_code == 200, candidates.text
    candidate_ids = {item["issue_id"] for item in candidates.json()}
    assert str(existing.id) in candidate_ids

    confirmed = await client.post(
        f"/api/v1/reports/{report['id']}/confirm",
        json={"accept": True, "duplicate_issue_id": str(existing.id)},
    )
    assert confirmed.status_code == 200, confirmed.text
    body = confirmed.json()
    assert body["report"]["status"] == "CONSOLIDATED"
    assert body["issue"]["id"] == str(existing.id)

    public_issue = await client.get(f"/api/v1/issues/{existing.id}")
    assert public_issue.status_code == 200
    assert public_issue.json()["confirmation_count"] == existing.confirmation_count + 1


async def test_media_privacy_and_validation(client: AsyncClient, second_client: AsyncClient, database) -> None:
    await login(client, "citizen@example.com")
    report = await _create_report(client)
    upload = await client.post(
        f"/api/v1/reports/{report['id']}/media",
        files={"file": ("evidence.png", png_bytes(), "image/png")},
    )
    assert upload.status_code == 201
    media_id = upload.json()["media"]["id"]

    owner_url = await client.get(f"/api/v1/media/{media_id}/url")
    assert owner_url.status_code == 200
    assert owner_url.json()["url"].startswith("memory://private/")

    await login(second_client, "citizen2@example.com")
    denied = await second_client.get(f"/api/v1/media/{media_id}/url")
    assert denied.status_code == 404

    other_upload = await second_client.post(
        f"/api/v1/reports/{report['id']}/media",
        files={"file": ("evidence.png", png_bytes(), "image/png")},
    )
    assert other_upload.status_code == 404

    unsupported = await client.post(
        f"/api/v1/reports/{report['id']}/media",
        files={"file": ("notes.txt", b"not an image", "text/plain")},
    )
    assert unsupported.status_code == 422

    public_before = await second_client.get(f"/api/v1/media/{media_id}/url?public=true")
    assert public_before.status_code == 404


async def test_outside_city_location_and_missing_location(client: AsyncClient, database) -> None:
    await login(client, "citizen@example.com")
    outside = await client.post(
        "/api/v1/reports",
        json={
            "description": "Pothole outside configured city boundary",
            "location": {"lat": 19.9, "lon": 72.0},
        },
    )
    assert outside.status_code == 422
    assert outside.json()["error"]["code"] == "LOCATION_UNVERIFIED"

    draft = await client.post(
        "/api/v1/reports",
        json={"description": "[TEST:pothole] Missing location report"},
    )
    assert draft.status_code == 201
    submitted = await client.post(f"/api/v1/reports/{draft.json()['id']}/submit")
    assert submitted.status_code == 422
    assert submitted.json()["error"]["code"] == "LOCATION_REQUIRED"


async def test_ai_failure_is_visible_and_retryable(client: AsyncClient, database) -> None:
    settings = get_settings()
    original_mode = settings.ai_mode
    settings.ai_mode = "disabled"
    try:
        await login(client, "citizen@example.com")
        report = await _create_report(client)
        submitted = await client.post(f"/api/v1/reports/{report['id']}/submit")
        assert submitted.status_code == 200, submitted.text
        body = submitted.json()
        assert body["status"] == "AI_FAILED"
        assert body["latest_analysis"]["status"] == "FAILED"
        assert body["latest_analysis"]["error_code"] == "AI_DISABLED"
    finally:
        settings.ai_mode = original_mode

    retried = await client.post(f"/api/v1/reports/{report['id']}/analyze")
    assert retried.status_code == 200, retried.text
    assert retried.json()["status"] == "PENDING_CITIZEN_CONFIRMATION"


async def test_report_page_and_ai_run_access(client: AsyncClient, database) -> None:
    await login(client, "citizen@example.com")
    for _ in range(3):
        await _create_report(client)
    listing = await client.get("/api/v1/reports/me?page=1&page_size=2")
    assert listing.status_code == 200, listing.text
    body = listing.json()
    assert body["pagination"]["total"] == 3
    assert len(body["items"]) == 2
    assert body["pagination"]["has_next"] is True


async def test_broker_failure_is_visible_and_retryable(client: AsyncClient, monkeypatch) -> None:
    from app.workers.celery_app import celery_app

    await login(client, "citizen@example.com")
    report = await _create_report(client)
    settings = get_settings()
    monkeypatch.setattr(settings, "task_dispatch", "celery")
    monkeypatch.setattr(settings, "environment", "production")

    def unavailable(*args, **kwargs):
        raise ConnectionError("broker unavailable")

    monkeypatch.setattr(celery_app, "send_task", unavailable)
    response = await client.post(f"/api/v1/reports/{report['id']}/submit")
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "AI_FAILED"
    assert response.json()["latest_analysis"]["error_code"] == "AI_DISPATCH_FAILED"
    monkeypatch.setattr(settings, "task_dispatch", "inline")
    monkeypatch.setattr(settings, "environment", "test")
    retry = await client.post(f"/api/v1/reports/{report['id']}/analyze")
    assert retry.status_code == 200, retry.text
    refreshed = await client.get(f"/api/v1/reports/{report['id']}")
    assert refreshed.json()["latest_analysis"]["status"] == "SUCCEEDED"
