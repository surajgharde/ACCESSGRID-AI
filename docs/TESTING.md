# Testing Strategy and Actual Results

## Layers

### Backend integration tests (primary)
Pytest runs against a dedicated PostgreSQL test database (`TEST_DATABASE_URL`), created with PostGIS + pgvector.
`tests/conftest.py` truncates only application tables before each test and seeds a deterministic baseline. The development
database is never touched.

Coverage groups (full suite: 92 passed, 1 skipped):

- app health/readiness and error envelope;
- registration/login/logout, Argon2, duplicate email, weak passwords, session expiry/idle timeout, CSRF failures,
  invalid credentials, rate limiting, role escalation attempts, officer provisioning permissions;
- report drafts, media upload authorization/privacy, geospatial location validation, inline AI analysis, draft
  corrections, confirmation, duplicate candidate/link, AI failure visibility and retry, pagination;
- public listing/filtering/bbox, issue confirmation idempotency, cross-city isolation, assignment accept/reject,
  lifecycle validation, officer transition constraints, public/authority payload leakage checks;
- duplicate detection, RAG ingestion/search, prompt-injection resistance, strict structured output rejection,
  missing credentials, timeout/rate-limit handling, labeled multilingual dataset;
- deterministic routing fixtures: shortest vs profile-aware, hard stairs/narrow/missing-ramp barriers, blocked crossing,
  temporary obstruction, isolated destination, resolved/reopened recalculation, missing graph, snap failure, pilot timing;
- public map GeoJSON/privacy/clustering/bbox, destination/infrastructure layers, SSE broker resync with Last-Event-ID,
  multiple clients, event filtering and public-payload privacy;
- completion evidence and AI comparison (advisory only), human verification decisions (verified/partial/insufficient),
  priority determinism/manual override, simulation isolation, dependency synergy, budget constraint/optimality,
  severity-first baseline comparison, missing costs, notifications, audit history, government adapters/PDF,
  analytics real-vs-demo separation, SLA summary, progress evidence, request-info and manual report merge/unmerge.

### Canonical client + Expo
- `client`: Vitest/RTL utility and form tests (9 passed), strict TypeScript + Vite production build.
- Playwright public-shell smoke tests (4 passed) against the live Vite client.
- Manual Playwright wired checks against the running Compose backend/client: demo login, dashboard, public issues
  (6 cards), live map (6 issue controls), citizen report submission, asynchronous AI draft envelope, duplicate/confirm
  UI and custom confirmation dialog.
- Expo shell: TypeScript pass, Expo Doctor 20/20, web/iOS/Android bundle exports succeeded, and Expo web redirected to the
  canonical web client. No iOS/Android emulator or physical-device launch was available; that remains a testing gap.

### GCP deployment assets (not a live GCP apply)
- `./deploy/gcp/validate.sh` passed: shell syntax, production Compose interpolation, Caddy HTTP/TLS config
  validation, `terraform fmt -check`, `terraform init -backend=false` and `terraform validate`.
- Ran the production-style Compose stack locally with Caddy in front, internal-only Postgres/Redis/MinIO, and the
  `local/accessgrid` images. All eight services started; `/ready` reported database, Redis and storage true.
- Through Caddy: demo login, report creation, image upload, private presigned URL fetched over the separate media port
  (HTTP 200, `image/png`), API proxy 200, and `/api/v1/map/events` streamed `retry` + connected.
- Added production first-run commands (`create-admin`, `init-city`) with 3 database tests and unit tests for corrupt
  image handling and public-endpoint TLS signing.
- **Not executed:** `terraform apply`, Cloud Build trigger execution, Let's Encrypt issuance, VM startup script on GCE,
  or a live production bootstrap. No GCP credentials/project were available. These remain operator-supervised steps,
  not claimed cloud results.

### Real integrations
- **MinIO**: verified live against a MinIO S3-compatible endpoint: bucket creation, private put/get, presigned GET over
  HTTP (200), public copy, public signed GET (200), health check. No failure was hidden.
- **Real Gemini**: test is included but skipped unless `AI_MODE=real` and `GEMINI_API_KEY` are present. No API key was
  available in this environment; actual real inference is therefore **not claimed**.
- **OpenStreetMap/OSMnx**: importer and demo fixture are implemented. The optional `requirements-geo.txt` was not
  installed and no live Overpass network import was executed in this environment; the deterministic synthetic graph is
  used for all routing tests.
- **Docker Compose**: a live stack was verified with a locally available MinIO image override — all services healthy,
  public media HTTP 200, client frontend + API proxy + SSE through Nginx, Celery analysis and outbox notifications. The
  official `minio/minio` pull is blocked in this environment (see `BUILD_PROGRESS.md`).

## Commands (actual)

```bash
# Backend (from backend/)
.venv/bin/pytest
# Actual result: 92 passed, 1 skipped in 124.40s (skip = real Gemini credentials absent)

# Canonical client (from client/)
pnpm test
# Actual result: 2 files / 9 tests passed

pnpm test:e2e
# Actual result: 4 Playwright smoke tests passed

pnpm build
# Actual result: strict TypeScript check passed; Vite production build succeeded

# Expo shell (from client/expo/)
npx tsc --noEmit
npx expo-doctor
# Actual result: TypeScript pass; Expo Doctor 20/20
npx expo export --platform web --output-dir dist-web
npx expo export --platform ios --platform android --output-dir dist-native
# Actual result: all bundle exports succeeded

# Migration status
.venv/bin/alembic upgrade head
# 0001_extensions -> 1581d3d3fd1c applied; PostGIS 3.4.3, pgvector 0.6.2 verified

# Synthetic optimizer benchmark
.venv/bin/python ../scripts/benchmark_repair_optimizer.py
# Actual: severity-first selects expensive repair (cost 150, benefit 0);
# dependency-aware selects both dependent repairs (cost 110, benefit 2, remaining 40)
```

## Seed/migration safety

- Test schema is created by Alembic, not `create_all`.
- Tests run sequentially with a single session-scoped event loop; the test engine uses `NullPool`.
- The `alembic_version` table and PostGIS system tables are excluded from truncation.
- Outbox dispatch/notifications run inline in tests; Celery is exercised through the same task functions.

## Not executed / open testing gaps

- Real Gemini inference smoke (no credentials).
- Live OSM import (optional dependency/network not installed in this environment).
- Native Expo Go launch on a physical device/emulator (JS bundles validated only).
- Native PDF/share sheets and native push notifications.
- Automated accessibility audit (axe/WAVE) and visual regression baselines.
- Load/soak testing of Celery/Redis/SSE at scale.
- Live `terraform apply` / Cloud Build deployment on a real GCP project (assets validated locally only).

## Review verification — 2026-12-03

Latest local results supersede the historical counts above: backend **100 passed, 1 skipped**;
canonical client **11 unit tests + 4 browser tests**; alternate frontend **6 unit tests +
2 browser tests**. Both TypeScript/Vite builds pass. Expo TypeScript, Doctor (20/20), and
web/iOS/Android exports pass. Deployment validation includes two mocked release-bookkeeping
tests. See `BUILD_PROGRESS.md` for reproduced defects, commands and live local smoke checks.

`./scripts/test-backend.sh` now reads TEST_DATABASE_URL from the process environment or
root/backend `.env` files. Test mode requires a PostgreSQL database name ending in `_test`,
and both application and Alembic use that isolated target. Configure a real matching
password; the development DATABASE_URL is never a test fallback. Tests truncate their
isolated database, so do not use a shared test database concurrently.

Cloud/GitHub deployment and physical native-device execution remain unverified.
