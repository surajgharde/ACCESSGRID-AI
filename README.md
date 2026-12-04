# ACCESSGRID AI

**Civic infrastructure intelligence for every pedestrian.**

ACCESSGRID AI is a full-stack civic platform for Pune/Pimpri-Chinchwad (extensible to other cities). Citizens submit
multimodal infrastructure reports in Marathi, Hindi or English; Gemini proposes a strict structured draft that the
citizen must review and correct; moderated reports become public map issues; municipal teams manage an audited repair
lifecycle; and deterministic graph models explain pedestrian accessibility, simulate repairs and optimise a repair
budget using user-provided costs.

> This is a production-oriented hackathon application, not an official government system. It never invents government
> integrations, repair costs, coordinates, affected population counts, or accessibility guarantees. Demo records are
> marked **DEMO**.

## Why it is not an AI wrapper

- **AI is advisory and structured**: Gemini output is validated with `extra="forbid"` schemas. Coordinates, costs,
  dimensions, legal conclusions and department contacts are structurally impossible.
- **Human-controlled consolidation**: duplicate reports are suggested via PostGIS + category + pgvector + perceptual
  hash, but are never automatically merged. Administrators can merge and unmerge with an audit trail.
- **Accessibility-aware routing**: wheelchair/stroller profiles treat known stairs, missing ramps, narrow paths and
  blocked crossings as hard barriers. Distance baseline, recommended route and alternative are all returned with
  explanations and unknown-condition flags.
- **Deterministic repair intelligence**: priorities and repair plans are computed from stored data and graph simulation,
  not by asking an LLM for numbers. Simulations run on an isolated graph copy.
- **Proof-of-access verification**: AI compares before/after evidence but cannot certify resolution or accessibility.
  A separate human verification decision is required, and the submitting officer cannot verify their own evidence.
- **Government honesty**: internal assignment and downloadable documents are never presented as external government
  submission. An external adapter is disabled unless a verified endpoint, authorization and response contract exist.

## Technology

Frontend: React 19, TypeScript, Vite, Tailwind CSS, shadcn-style components, TanStack Query, React Router, MapLibre GL.
Backend: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.1 async, Alembic, PostgreSQL 16 + PostGIS + pgvector, Redis,
Celery, MinIO (S3), Google Gen AI SDK, NetworkX, Shapely, ReportLab. Testing: Pytest, Vitest, Playwright. Deployment:
Docker Compose + Nginx locally; Docker Compose + Caddy on any Docker host; GitHub-connected Cloud Build +
Cloud Run + Cloud SQL on GCP, or Terraform + Cloud Build + Caddy on a GCP VM.

Locked versions are in `backend/requirements.txt`, `client/package.json`, `client/expo/package.json` and `TECHNICAL_REQUIREMENTS.md`.

## Quick start with Docker Compose

Prerequisites: Docker + Docker Compose. Python/Node are only needed for non-Docker development.

```bash
cp .env.example .env
# Set a strong SECRET_KEY, POSTGRES_PASSWORD, S3_ACCESS_KEY_ID/S3_SECRET_ACCESS_KEY.
# For a local deterministic demo: AI_MODE=test (never in production), DEMO_PASSWORD=<dev-only value>.
# For real Gemini: AI_MODE=real and GEMINI_API_KEY=<key>.

docker compose build
docker compose up -d
# backend runs `alembic upgrade head` automatically

# Optional deterministic demo data (only when SEED_DEMO_DATA=true and DEMO_PASSWORD is set in the environment):
docker compose exec backend python -m app.seed
```

- Frontend: http://localhost:8080 (canonical client/)
- API + OpenAPI docs: http://localhost:8000/docs
- Health / readiness: http://localhost:8000/health and `/ready`
- MinIO console: http://localhost:9001

The Compose backend uses MinIO, Redis, Celery worker and Celery beat. `AI_MODE=test` is a deterministic fixture mode
clearly labelled in analysis runs; production rejects it.

## Deploy with Docker on any host

`deploy/docker/` is a production stack that builds every image from this
repository's Dockerfiles and runs anywhere Docker and the Compose plugin are
installed — a VPS, an on-prem server or a workstation. No cloud registry,
Cloud Build or Terraform is required.

```bash
cd deploy/docker
cp .env.example .env
# Fill in every "replace-me" value; openssl rand -hex 32 generates the secrets.
./deploy.sh
```

`deploy.sh` validates the Compose file, builds the images, starts the stack,
waits for each service to report healthy and then checks the backend's `/ready`
endpoint. Caddy is the only container with published ports: it terminates TLS
and proxies to Nginx and MinIO, while PostgreSQL, Redis and MinIO stay on the
private Compose network. Setting `SITE_ADDRESS` to a hostname provisions a
Let's Encrypt certificate automatically; `:80` serves plain HTTP for a LAN or
demo host.

Check the assets without deploying — this also runs in CI:

```bash
./deploy/docker/validate.sh
```

See [deploy/docker/README.md](deploy/docker/README.md) for the HTTPS and
plain-HTTP configurations, media URL requirements, upgrades, backups and
day-to-day operation.

## Deploy to GCP Cloud Run (GitHub-connected Dockerfile build)

The shortest path to a public URL: connect this GitHub repository to Cloud Run
and let it build the root [`Dockerfile`](Dockerfile). That image bundles the
canonical client and the API in one container — nginx listens on `$PORT`,
serves the built SPA and proxies `/api/*` to uvicorn on loopback — so one
service needs no CORS, no second URL and no reverse proxy of its own. Cloud
SQL for PostgreSQL provides PostGIS, pgvector and pg_trgm; migrations run at
container start.

```
git push origin main  ->  Cloud Build (/Dockerfile)  ->  Cloud Run revision
```

In the console: **Cloud Run → Deploy container → Service → Continuously deploy
from a repository**, authorise the Cloud Build GitHub App, pick branch `^main$`,
**Build type: Dockerfile**, source location `/Dockerfile`. Database, secrets,
environment variables, the Cloud SQL connection and the service settings are
listed step by step in
[deploy/cloudrun/README.md](deploy/cloudrun/README.md), with
[deploy/cloudrun/env.yaml.example](deploy/cloudrun/env.yaml.example) as the
variable checklist.

This topology runs without Celery, beat or Redis (`TASK_DISPATCH=inline`), and
with in-instance media storage until you point `STORAGE_BACKEND=minio` at a GCS
bucket over the S3-compatible XML API. Both limits, and the production
switches, are spelled out in that guide. Validate the assets without GCP
credentials:

```bash
./deploy/cloudrun/validate.sh
```

## Deploy to GCP on a VM (Terraform + repo-connected Cloud Build)

The repository includes a Terraform + Cloud Build path for a single Compute
Engine VM running the same Docker Compose stack. Cloud Build builds the
database, backend and frontend images, pushes them to Artifact Registry, then
deploys over IAP. Caddy terminates TLS (optional custom domain) and the only
public ports are 80/443; 9000 is opened only for the HTTP demo media profile.

```bash
cp infrastructure/gcp/terraform.tfvars.example infrastructure/gcp/terraform.tfvars
# set project_id, domain, GitHub owner/repo and optional gemini_api_key
cd infrastructure/gcp
terraform init && terraform apply
cd ../..
# then build/deploy once from the repository root, or push to the connected branch
terraform -chdir=infrastructure/gcp output -raw manual_build_command | bash
```

See [infrastructure/gcp/README.md](infrastructure/gcp/README.md) for repo
connection, DNS, demo credentials, production first-run bootstrap, backups,
rollback and limitations. Validate the deployment assets without GCP
credentials:

```bash
./deploy/gcp/validate.sh
```

The GCP path has **not** been applied to a live project in this environment;
Terraform, Compose and Caddy were validated locally and the stack was run
locally through Caddy. Do not report it as a proven cloud deployment until you
have applied it.

## Local development (without the full container stack)

```bash
# 1. Start PostgreSQL with PostGIS + pgvector
docker build -f infrastructure/docker/Dockerfile.db -t accessgrid-db:dev .
docker run -d --name accessgrid-db \
  -e POSTGRES_USER=accessgrid -e POSTGRES_PASSWORD=accessgrid \
  -e POSTGRES_DB=accessgrid -p 5432:5432 accessgrid-db:dev
docker exec accessgrid-db psql -U accessgrid -d accessgrid -c "CREATE DATABASE accessgrid_test;"

# Optional Redis and MinIO for background/live features
docker run -d --name accessgrid-redis -p 6379:6379 redis:7-alpine
docker run -d --name accessgrid-minio \
  -e MINIO_ROOT_USER=accessgrid -e MINIO_ROOT_PASSWORD=accessgrid-minio-dev \
  -p 9000:9000 -p 9001:9001 minio/minio server /data --console-address ":9001"

# 2. Backend
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
cp ../.env.example ../.env   # then edit values
.venv/bin/alembic upgrade head
.venv/bin/python -m app.seed             # requires SEED_DEMO_DATA=true + DEMO_PASSWORD
.venv/bin/uvicorn app.main:app --reload --port 8000

# 3. Canonical web client (new terminal)
cd client
pnpm install
pnpm dev   # http://localhost:3000, proxies /api to :8000
```

Test mode selects `TEST_DATABASE_URL` and refuses database names that do not end in `_test`.
The test script reads this value from the environment or `.env`; its credentials must match your running PostgreSQL.

Local `.env` used by the tests/dev normally sets `AI_MODE=test`, `STORAGE_BACKEND=memory`, `TASK_DISPATCH=inline` for a
deterministic quick start. Use MinIO + Celery + real Gemini for a production-like run.

## Environment

See `.env.example` for the complete list. Important values:

| Variable | Purpose |
|---|---|
| `DATABASE_URL` / `TEST_DATABASE_URL` | async PostgreSQL DSNs; tests use the isolated test DB |
| `REDIS_URL`, `CELERY_*` | rate limits, SSE, Celery |
| `SECRET_KEY` | CSRF and session binding; strong random value required in production |
| `AI_MODE` | `real`, `test`, `demo`, `disabled`; test/demo rejected in production |
| `GEMINI_API_KEY` | required only for real AI mode |
| `GEMINI_MULTIMODAL_MODEL`, `GEMINI_EMBEDDING_MODEL` | configurable model identifiers |
| `S3_*` | MinIO/S3 endpoint, credentials and private/public buckets |
| `TASK_DISPATCH` | `celery` (production) or `inline` (tests/local) |
| `SEED_DEMO_DATA`, `DEMO_PASSWORD` | development-only synthetic seed gate |
| `ALLOWED_ORIGINS` | exact frontend origins for credentialed CORS |
| `GOVERNMENT_EXTERNAL_ADAPTER_*` | disabled external-adapter framework; never point at an invented endpoint |

Production startup refuses the default development secret, insecure cookies, memory storage and test/demo AI modes.

## Demo data

When `SEED_DEMO_DATA=true` and a `DEMO_PASSWORD` is set, `python -m app.seed` idempotently creates fictional accounts,
a synthetic city boundary, wards, jurisdictions, departments, routing rules, a demo pedestrian graph, destinations,
issues/history, and a synthetic knowledge document. The demo seed does **not** represent real officials or real
municipal activity.

A reproducible synthetic graph fixture is also available:

```bash
cd backend
python ../scripts/load_demo_graph.py --city-code PUNE
```

OpenStreetMap import (optional; requires `pip install -r requirements-geo.txt` and network access):

```bash
cd backend
python ../scripts/import_osm.py --bbox 73.78,18.46,73.90,18.56 --network walk
```

Imported OSM data is unverified; missing attributes remain unknown. Attribution: © OpenStreetMap contributors (ODbL).

## Accessibility

The canonical client targets **WCAG 2.2 Level AA**, enforced by two test layers: `axe-core` over
components in `client/src/a11y.test.tsx`, and `@axe-core/playwright` over real pages in both light
and dark mode in `client/e2e/a11y.spec.ts`, alongside keyboard journeys for the skip link, route
focus, the dialog focus trap and form error focus. A stylesheet test parses the palette in
`client/src/styles.css` — hex tokens and `color-mix()` percentages — and fails if a documented
contrast pair drops below its threshold.

This is a conformance target supported by automated checks, not a certified audit: no third-party
audit and no assistive-technology user testing have been performed, the map canvas is third-party,
and the interface is English-only. See [docs/ACCESSIBILITY.md](docs/ACCESSIBILITY.md) for the full
list of what is and is not covered.

## Tests

```bash
# Backend: isolated accessgrid_test database; never the development database
cd backend
ENVIRONMENT=test TEST_DATABASE_URL=postgresql+asyncpg://accessgrid:accessgrid@localhost:5432/accessgrid_test \
  .venv/bin/alembic upgrade head
ENVIRONMENT=test TEST_DATABASE_URL=postgresql+asyncpg://accessgrid:accessgrid@localhost:5432/accessgrid_test \
  AI_MODE=test STORAGE_BACKEND=memory TASK_DISPATCH=inline REDIS_ENABLED=false \
  .venv/bin/pytest
# or
./scripts/test-backend.sh

# Canonical web client tests, build and browser E2E
cd client
pnpm install
pnpm test
pnpm build
npx playwright install chromium
pnpm test:e2e

# Expo project validation (native bundles + web export)
cd expo
npm ci
npx tsc --noEmit
npx expo-doctor
npx expo export --platform web --output-dir dist-web
npx expo export --platform ios --platform android --output-dir dist-native
```

Real Gemini smoke test requires both `AI_MODE=real` and `GEMINI_API_KEY`; otherwise it is skipped and the skip is
reported honestly. MinIO integration was verified separately against a live MinIO endpoint (see `BUILD_PROGRESS.md`).

## Repository map

```
backend/app/
  api/v1/        versioned REST routers
  core/          config, logging, errors, CSRF, sessions/RBAC dependencies, lifecycle
  models/        SQLAlchemy models + enums
  schemas/       Pydantic request/response contracts
  services/      auth, reports, issues, media, geo, dedup, knowledge, outbox, government, analytics
  ai/            Gemini gateway + strict schemas + deterministic fixture mode
  geo/           OSM importer + synthetic demo graph loader
  routing/       profiles, explainable graph routing, mobility impact
  optimization/  counterfactual simulation + budget planning
  verification/  evidence workflow + human decision
  workers/       Celery app/tasks and inline dispatch
  tests/         isolated PostgreSQL tests
client/src/      canonical web client (React/Vite/MapLibre)
client/expo/     Expo Go native WebView shell
frontend/        earlier alternate frontend (not built by Compose)
infrastructure/  database Dockerfile, Nginx configuration, GCP Terraform
Dockerfile       single-container image (SPA + API) built by Cloud Run from GitHub
deploy/cloudrun/ Cloud Run nginx front, entrypoint, variable checklist and guide
deploy/docker/   portable production Compose stack built from this repo's Dockerfiles
deploy/gcp/      production-style Compose, Caddy, Cloud Build and VM scripts
scripts/         dev/seed/test helpers, OSM import, demo graph, benchmark
datasets/        labelled AI cases + deterministic demo graph + benchmark notes
docs/            accessibility, testing, geospatial and demo guides
```

## Expo Go / native

The client includes `client/expo`, a native Expo shell that loads the canonical web app. It preserves sessions,
CSRF, media upload, MapLibre maps, SSE and every municipal workflow. See [client/README.md](client/README.md) for
emulator/simulator/physical-device URLs and limitations.

## Documentation

- [PRD.md](PRD.md) — product requirements and journeys
- [TECHNICAL_REQUIREMENTS.md](TECHNICAL_REQUIREMENTS.md) — locked stack, data model, contracts, limits
- [ARCHITECTURE.md](ARCHITECTURE.md) — Mermaid system/workflow/ER diagrams and decisions
- [API_SPECIFICATION.md](API_SPECIFICATION.md) — endpoints, roles, payloads, error contract
- [SECURITY.md](SECURITY.md) — auth/CSRF/RBAC/media/AI/deployment security
- [BUILD_PROGRESS.md](BUILD_PROGRESS.md) — stages, actual commands, actual test results, blockers
- [client/README.md](client/README.md), [client/expo/README.md](client/expo/README.md)
- [deploy/cloudrun/README.md](deploy/cloudrun/README.md) — Cloud Run deployment from GitHub with a Dockerfile build
- [deploy/docker/README.md](deploy/docker/README.md) — portable Docker deployment on any host
- [infrastructure/gcp/README.md](infrastructure/gcp/README.md) — GCP repo-connected deployment
- [docs/ACCESSIBILITY.md](docs/ACCESSIBILITY.md) — WCAG 2.2 AA target, what is tested, what is not covered
- [docs/TESTING.md](docs/TESTING.md), [docs/GEOSPATIAL.md](docs/GEOSPATIAL.md), [docs/DEMO_GUIDE.md](docs/DEMO_GUIDE.md)
- [AGENTS.md](AGENTS.md) — permanent engineering rules

## Product limitations (intentional)

- No real government API integration is claimed. Internal portal/document export/external framework are separate.
- No automatic face/vehicle-plate recognition or redaction claim; manual redaction + approval supported.
- AI does not infer exact coordinates, dimensions, costs, legal conclusions or affected population counts.
- Unknown pedestrian infrastructure remains unknown; routes are not guaranteed safe or accessible.
- Mobility-impact metrics are modelled samples, not population counts.
- External adapters require verified configuration; the default is disabled.

Pedestrian map data imported from OSM requires attribution to © OpenStreetMap contributors (ODbL). Synthetic demo
records are independently labelled and must not be presented as real government data.

### Pune demo and map views

The idempotent demo seed now includes 28 additional fictional reports across 14
Pune neighbourhoods, illustrative areas and demo transit destinations. These
are approximate locations, not real complaints, surveyed boundaries or verified
facilities. Every record is marked `is_demo`; UI labels identify DEMO content.
Run the existing development seed with `SEED_DEMO_DATA=true` and `DEMO_PASSWORD`
configured: `docker compose exec -T backend python -m app.seed`. Production
seeding is rejected. Existing records are retained.

The canonical client (also used by the Expo WebView) loads map configuration,
places, reports and homepage counts from the API. It supports MapLibre and
Leaflet, street/satellite/hybrid layers, device location, marker fitting,
fullscreen, and a viewing-angle control in MapLibre. Imagery is not live and
cannot certify accessibility; tilt is not terrain reconstruction. The small
demo routing graph remains a fixture, not a citywide navigation network.

Set backend `MAPBOX_PUBLIC_TOKEN` to a URL-restricted public `pk.` token to enable
Mapbox Streets and Satellite Streets. Without a token those options are hidden.
Never supply a secret Mapbox token. `MAP_SATELLITE_ENABLED=false` disables the
Esri imagery options. External tile providers require network access and remain
subject to their usage terms. Mapbox tiles need a working token/account. GCP
runtime environment secrets can carry these same backend variables.
