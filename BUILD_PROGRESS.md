# BUILD PROGRESS

Last updated: 2026-12-03

This file records what was actually built, executed and observed. Synthetic test/demo/benchmark data is labelled as such.
No real government integration, real official account, production Gemini run or real repair cost is claimed.

## Overall status

Prompts 1–5 of the supplied development brief are implemented end-to-end:

1. Foundation, documentation, environment, health/readiness, Docker scaffolding, frontend shell.
2. Database, auth/RBAC, geospatial persistence, civic issue core, seed data, media storage foundation.
3. Multimodal Gemini pipeline, structured outputs, duplicate detection, jurisdiction routing, RAG, moderation.
4. Geospatial import/fixtures, public map, SSE live updates, pedestrian graph, mobility profiles, accessible routing,
   mobility impact.
5. Municipal workflows, government adapters, deterministic priority, counterfactual repair simulation, dependency-aware
   budget optimisation, proof-of-access verification, notifications, analytics.

## Stage 1 — Foundation

Implemented:

- Monorepo layout (`backend/`, `frontend/`, `infrastructure/`, `scripts/`, `datasets/`, `docs/`, workflows).
- FastAPI application with structured JSON logging, request IDs, standard error envelope, CORS, security middleware.
- `GET /health` and dependency-aware `GET /ready` (DB + PostGIS/vector extensions, Redis, object storage, AI config).
- React/Vite/TypeScript/Tailwind application shell with responsive navigation and public pages.
- Locked dependency manifests, `.env.example`, Docker Compose services, Nginx configuration, Makefile/scripts.
- PRD, technical requirements, architecture (Mermaid), API specification, security and agent rules.

Observed:

- App imports and OpenAPI schema generation succeeded.
- Health test suite passed (3/3 at that stage).
- PostgreSQL container with PostGIS + pgvector built and readiness checks reported both extensions.
- Initial Alembic extension migration `0001_extensions` applied.

## Stage 2 — Database, auth, geospatial persistence, core civic management

Implemented:

- Combined PostGIS + pgvector PostgreSQL image (`infrastructure/docker/Dockerfile.db`); verified PostGIS 3.4.3,
  pgvector 0.6.2.
- SQLAlchemy 2 async models and Alembic migration `1581d3d3fd1c_initial_schema` with 39 application tables plus
  identity/government/reporting/geospatial/repair/knowledge/operations domains.
- UUID PKs, UTC timestamps, FK/unique/CHECK constraints, partial unique active assignment index, GiST and HNSW indexes.
- Argon2 registration/login/logout/me, server-managed hashed sessions, absolute expiry + idle timeout, session revocation,
  signed double-submit CSRF bound to session, auth rate limiting, RBAC and city/department isolation.
- Controlled officer provisioning; self-registration can never become an officer/admin.
- Report drafts, private media upload/authorization, location point-in-polygon city/ward/jurisdiction matching, status
  history, issue lifecycle state machine, assignments, public issue listing/detail, moderation, audit logs, pagination.
- MinIO/S3 storage abstraction with MIME/size validation, image decoding, safe keys, private/public separation and signed
  URLs; in-memory backend explicitly limited to tests/dev.
- Idempotent demo seed with DEMO marking and environment-only password; custom DB/Redis/backend/frontend images.
- Tests for migrations/extensions, auth, CSRF, sessions, role escalation, isolation, transitions, geo validation,
  pagination, privacy and media authorization.

Observed at the end of this stage (before later stages): auth/admin/media/core issue tests passed; full suite continued to
grow in later stages. Migration status: `0001_extensions -> 1581d3d3fd1c` applied successfully. No secrets committed.

## Stage 3 — Multimodal AI, duplicates, routing rules, RAG

Implemented:

- Official `google-genai` gateway with configurable models, timeout, bounded retries/backoff, token logging, strict
  validation, explicit real/test/demo/disabled modes. Failure is visible and retryable; no silent fake fallback.
- Test/demo deterministic multilingual fixtures, clearly labelled in runs/UI, rejected in production.
- Report media + Celery/inline analysis pipeline; `AI_MODE=real` sends private media to Gemini via the official SDK.
- Strict AI schemas with `extra="forbid"`; coordinates/costs/legal/citizen-count fields are structurally impossible.
- Hybrid duplicate detection: PostGIS radius, taxonomy similarity, pgvector description similarity, perceptual hashes;
  candidates preserved, no automatic merge, manual merge/unmerge endpoints.
- PostGIS jurisdiction matching and verified department-rule routing; no rule → manual review.
- Source-backed civic knowledge ingestion (PDF/text, provenance, source URL), Gemini embeddings, pgvector retrieval,
  citation-backed extractive answer and explicit insufficient-evidence state. Prompt injection is treated as untrusted.
- Public media moderation and manual redacted replacement; raw media always private.
- AI/analysis status, draft correction/confirmation, duplicate candidate/link, knowledge search and moderation APIs.

Observed:

- Labeled multilingual/irrelevant/ambiguous/prompt-injection test dataset added; offline structured-output tests and
  invalid-output rejection passed.
- AI failure visibility/retry test passed (`AI_DISABLED` then successful retry).
- RAG ingestion/search citation test passed.
- Real Gemini smoke skipped: no `GEMINI_API_KEY`/real mode available. No real-inference result is claimed.
- MinIO live smoke earlier in the build: private put/get, signed GET HTTP 200, public copy/approved URL HTTP 200,
  health check true.

## Stage 4 — Public map, SSE, pedestrian graph and accessible routing

Implemented:

- OSMnx import module + script for a bounded pilot bbox, conservative tag mapping and unknown preservation; optional
  dependency documented. Deterministic synthetic demo graph + dataset + loader.
- MapLibre-compatible APIs: GeoJSON map issues (bbox/category/severity/status/search/cluster), issue detail, destinations,
  infrastructure edges. No private reporter data.
- Public live SSE endpoint using Redis Streams with `Last-Event-ID` replay, heartbeat, filtering, privacy allow-list and
  in-process fallback; frontend EventSource hook reconnects and refreshes markers.
- Routing engine over persisted networkx graph: distance baseline, profile-aware Dijkstra, hard barriers
  (stairs/width/ramp/impassable/active blockages), condition/uncertainty/issue penalties, alternative routes, segment
  explanations, known obstacles, unknown segments, explicit no-route.
- Mobility profiles GENERAL/WHEELCHAIR/ELDERLY/STROLLER with configurable preferences.
- Deterministic issue→edge matching with ambiguous cases left PENDING; publish/reopen hooks.
- Mobility impact API (destinations/OD pairs/detours/components per profile) and ward accessibility summary with
  observed-vs-modelled separation and documented assumptions; route snapshots persisted.

Observed tests:

- Shortest vs profile-aware routes; wheelchair avoids stairs, narrow edge and blocked crossing; baseline differs.
- Temporary obstruction, isolated destination, missing graph, snap failure, resolved/reopened recalculation pass.
- Map privacy/bbox/clustering/destinations/infrastructure pass.
- SSE broker replay with `Last-Event-ID`, multiple clients and event filtering pass.
- Pilot route performance: live local pilot graph (10-edge demo fixture) measured 5 wheelchair routes: first 113 ms, subsequent 19/16/25/23 ms (warm); response recommended 1510 m vs distance baseline 860 m, 6 segments, issue-aware barrier avoidance. Automated fixture test additionally asserts <2 s per request.
- Live OSM import not executed (OSMnx optional dependency/network not installed here); synthetic fixture used instead.

## Stage 5 — Municipal workflows, repair intelligence and verification

Implemented:

- Assignment accept/reject, acknowledgement, work start, completion/progress evidence, human verification decisions,
  reopening, comments, request-for-information, internal SLA targets and complete audit history.
- Internal authority portal adapter, downloadable complaint PDF, and disabled-by-default external adapter framework with
  honest status tracking (`SUBMITTED` only from a real configured adapter response).
- Deterministic priority engine with configurable weights, component breakdown, missing evidence, recommended action and
  audited manual override; no LLM numeric score.
- Counterfactual repair simulation on isolated graph copies; per-profile reachability/detour/component metrics; individual
  vs combined benefits and dependency/synergy detection. Operational graph is never modified.
- Budget optimisation using user-provided costs; severity-first and cost-benefit baselines; exhaustive subset evaluation
  for small sets (OPTIMAL status) and bounded greedy selection for larger sets (APPROXIMATE status); union-based benefits
  avoid double counting.
- Proof-of-access evidence workflow: private evidence, AI comparison advisory output (never terminal), human decision
  (`VERIFIED_RESOLVED`, `PARTIALLY_RESOLVED`, `NOT_RESOLVED`, `INSUFFICIENT_EVIDENCE`), submitter cannot self-verify,
  linked edge/graph updates and status/map recalculation on verified resolution.
- Transactional outbox + idempotent notification creation with inline/Celery dispatch; notification APIs.
- Analytics APIs separating actual recorded results from simulated/synthetic data (categories, jurisdictions, department
  workloads, resolution times, reopened/verified rates, hotspots, budget utilization, accessibility improvements).

Observed tests:

- All 11 workflow tests pass, including dependency planning (selected cheap dependent pair cost 110 within budget 150 vs
  expensive severity-first decoy benefit 0), simulation isolation, missing-cost exclusion, verification/partial/
  insufficient evidence, notifications/audit, merge/unmerge, SLA summary, progress evidence, request-info, government PDF
  and adapters, analytics demo separation.
- Benchmark (`scripts/benchmark_repair_optimizer.py`) actual output:
  - severity-first: selected expensive decoy repair, cost 150, remaining 0, benefit 0;
  - dependency-aware exact small set: selected both dependent repairs, cost 110, remaining 40, benefit 2.
  This is a synthetic benchmark, not a real repair-cost claim.

## Final verification (actual)

| Check | Actual result |
|---|---|
| Backend test suite | **92 passed, 1 skipped in 124.40 s** (skip = real Gemini smoke; credentials absent) |
| Canonical client unit tests | **2 files / 9 tests passed** (Vitest) |
| Canonical client build | Strict TypeScript check + Vite build succeeded; bundle warning >500 kB (MapLibre); client Docker image built |
| Database migration | Fresh empty DB upgraded: `0001_extensions` + `1581d3d3fd1c`; 43 public tables (incl. Alembic/PostGIS); PostGIS 3.4.3/pgvector 0.6.2 verified |
| MinIO smoke | buckets created; private put/get; signed URL HTTP 200; public copy/signed URL HTTP 200 |
| Docker backend integration | backend image + PostgreSQL + Redis + live MinIO: `/ready` all checks true; citizen report→upload→AI(test)→confirm→admin approve→public media URL HTTP 200 |
| Docker frontend proxy | canonical `client` image served 200; `/api/v1/issues` proxied; `/api/v1/map/events` streamed `retry`/connected through Nginx |
| Real Gemini | **Not run (skipped): no API key**. Not claimed. |
| Celery worker/beat (Compose) | Tasks succeeded; beat schedule file moved to writable `/tmp/celerybeat-schedule`; notification outbox processed |
| OSMnx live import | **Not run**: optional dependency/network; deterministic fixture used. Not claimed. |
| Playwright E2E | **4 public-shell tests passed** against the Vite client; manual wired Playwright flows also passed (demo login, 6 public issue cards, 6 map issue controls, AI report draft, custom confirmation). No native-device launch. |
| Expo shell | `tsc --noEmit` passed; `expo-doctor` **20/20**; web/iOS/Android JS bundle exports succeeded; Expo web redirect to the canonical client returned 200. |
| Full Docker Compose stack | **Verified** with a locally available MinIO image override (official `minio/minio` pull is blocked in this environment): db/redis/minio/backend/worker/beat/frontend all started healthy; `/ready` db+redis+storage true; client frontend 200; API proxy 200; SSE through Nginx 200; Celery `analyze_report_task` succeeded; outbox notification delivered |
| GCP deployment assets | `./deploy/gcp/validate.sh` passed: shell syntax, Compose config, Caddy HTTP/TLS validation, `terraform fmt -check`, `terraform validate` |
| GCP-style local stack | Caddy-fronted Compose stack with internal-only DB/Redis/MinIO: 8 services up, `/ready` all true, login, report+image upload, private presigned media through the Caddy media port HTTP 200, SSE streamed |
| Live GCP apply | **Not run**: no GCP credentials/project. Not claimed. |

## Commands executed (selected)

```bash
python3 -m venv backend/.venv && backend/.venv/bin/pip install ...
docker build -f infrastructure/docker/Dockerfile.db -t accessgrid-db:dev .
docker run -d --name accessgrid-db ... accessgrid-db:dev
cd backend && .venv/bin/alembic upgrade head
cd backend && .venv/bin/alembic -x db_url=.../accessgrid_test upgrade head
cd backend && .venv/bin/python -m app.seed
cd backend && .venv/bin/pytest
cd backend && .venv/bin/python ../scripts/benchmark_repair_optimizer.py
cd client && pnpm test && pnpm build
cd client/expo && npx tsc --noEmit && npx expo-doctor
docker compose config
docker compose build backend frontend
docker compose up -d db redis
docker run ... accessgrid-ai-backend ...  # live MinIO integration
curl http://localhost:8000/ready
docker compose -f compose.yaml -f /tmp/opencode/minio-override.yaml up -d
docker compose exec backend python -m app.seed
# Celery async report analysis + outbox notification verified through the compose stack
# full report→media→AI→moderation→signed public-media HTTP 200 verified
./deploy/gcp/validate.sh
cd backend && .venv/bin/python -m app.bootstrap --help
# production-style stack: Caddy + internal-only DB/Redis/MinIO
docker compose --env-file .env --env-file release.env up -d
curl http://localhost:8088/health
# upload/report/presigned media and SSE verified through Caddy
```

## Technical decisions recorded

1. Repository root is the project root; a redundant `accessgrid-ai/` nesting level was avoided.
2. Single initial table migration generated from model metadata + extension migration; explicit Alembic versioning is
   retained for all future changes.
3. Test/demo AI modes are deterministic fixtures, not fake "real" inference, and are rejected in production.
4. Test DB is isolated; the development database is never used by pytest.
5. SSE uses Redis Streams (replay/resync) with a local fallback; only public `issue.*` events may cross it.
6. Internal assignment and document exports remain distinct from external government submission; external adapter is
   disabled by default and cannot invent endpoints.
7. Priorities/repair plans are deterministic; exact optimization is bounded by candidate count; larger sets are labelled
   approximate.
8. Public media URLs use a separate browser-reachable signing endpoint while backend I/O stays on the internal MinIO
   endpoint.
9. Compose backend/worker/beat share one tagged image (`accessgrid-ai-backend:local`) so upgrades do not leave stale
   service images.
10. OR-Tools was deliberately not introduced for the repair objective: connectivity benefit is a non-additive union
    evaluated by graph simulation, so a linear CP-SAT model would not represent the objective honestly. Small candidate
    sets use exhaustive optimal subset evaluation; larger sets use bounded greedy marginal-benefit selection and are
    labelled APPROXIMATE. A future CP-SAT path would be suitable only for a separately documented linear approximation.

## Post-Prompt 5 — canonical client review and Expo integration

The repository received a v0-generated client in `client/`. It was reviewed rather than accepted blindly.

Actual fixes applied:

1. Removed leftover Next.js `app/` files, `next-env.d.ts`, `next.config.mjs`, dead component config and unused Next/v0
   dependencies. The canonical client is Vite + React + Tailwind 4.
2. Fixed real API-contract mismatches:
   - `/reports/{id}/draft` is an envelope (`{ report_id, report_status, draft, … }`), not the draft object itself.
   - `/notifications/unread-count` returns `{ unread }` (the UI read nonexistent `unread_count`/`count`).
   - Officer provisioning uses `temporary_password`, and the audit actor filter uses `actor_user_id`.
   - Authority comments use `body`; report linking uses `link_type` + `notes`; edge links now receive backend link IDs and
     `match_status`; moderation media decisions send booleans; repair candidate cost sources use backend enum values.
   - Knowledge citations read `published_at`/`document_id`; timeline entries read `new_status`.
   - Public map GeoJSON now populates the map sidebar instead of being treated as a paginated `items` list.
   - Municipal admins can open the Admin workspace for officer provisioning; platform-only tabs remain protected.
3. Replaced `window.confirm` with an in-app accessible confirmation dialog. Native WebViews do not reliably show JS
   confirm dialogs, so destructive/important authority actions now work in Expo Go.
4. Added a PWA manifest and link previews for the canonical client.
5. Switched Compose’s `frontend` service to build/serve `client/`; the earlier `frontend/` tree remains as an alternate
   reference and is not deployed by Compose.
6. Added `client/expo/` (Expo SDK 58, React Native 0.88, WebView 14):
   - loads the canonical web app so cookies/CSRF, MapLibre, SSE, media upload and authority workflows are identical;
   - in-app URL editor persisted with AsyncStorage, Android back handling, reload, loading/error states, and external links
     opened with `Linking`;
   - camera/photo/microphone/location permission descriptions and local-development cleartext configuration;
   - Expo web redirects to the canonical web client instead of duplicating DOM UI.
7. Client web Docker image was built and served on port 8080 with `/api` and SSE proxied by Nginx.

Actual validation:

| Check | Actual result |
|---|---|
| `cd client && pnpm build` | passed |
| `cd client && pnpm test` | **9 passed** |
| `cd client && pnpm test:e2e` | **4 passed** |
| Playwright wired flow against live backend | demo login → dashboard → 6 issue cards → 6 map issue controls → report upload/location → AI draft rendered → custom confirmation dialog → report moved to PENDING_REVIEW |
| `cd client/expo && npx tsc --noEmit` | passed |
| `npx expo-doctor` | **20/20 checks passed** |
| `npx expo export --platform web` / `ios` / `android` | all succeeded |
| Expo web redirect | served export on :8082 and redirected to :8080 successfully |
| Docker client image | built and served 200; API proxy 200; SSE connected |

Not claimed: native Expo Go launch on a physical phone/emulator (no emulator available here), native push notifications,
native-only navigation transitions, or an offline native screen tree. The Expo mode is explicitly a WebView shell over
the canonical web application.

## Post-Prompt 6 — GCP deployment path (repo-connected Cloud Build)

Added a Terraform + Cloud Build deployment path that keeps the tested Compose topology on one GCE VM instead of
forcing Celery, MinIO and SSE into a Cloud Run split.

What was added:

- `infrastructure/gcp/`: VPC, static IP, firewall (80/443; 9000 only in HTTP demo), Debian VM, attached data disk,
  daily snapshot policy, Artifact Registry, Secret Manager runtime env, IAM, optional GitHub Cloud Build trigger,
  optional HTTPS uptime check.
- `deploy/gcp/`: production-style Compose (only Caddy publishes ports), Caddy HTTP/TLS configs, Cloud Build
  db/backend/frontend image build + IAP deploy, Secret Manager refresh script, release/rollback script, validation
  script.
- Production first-run CLI (`backend/app/bootstrap.py`): `create-admin` and `init-city`. Production no longer depends
  on demo seeding; the operator must supply a verified boundary and can provision officers afterwards.
- S3 signing client now derives its TLS scheme from the public endpoint, so `https://media.<domain>` works while the
  internal MinIO connection stays HTTP. Corrupt images now return a validation error instead of a 500.
- CI validates shell/Compose/Caddy/Terraform assets without GCP credentials.

Actual validation:

| Check | Actual result |
|---|---|
| Backend suite | **92 passed, 1 skipped in 124.40 s** (new bootstrap/storage tests included) |
| `./deploy/gcp/validate.sh` | passed: shell syntax, Compose interpolation, Caddy HTTP+TLS validation, `terraform fmt -check`, `terraform validate` |
| Production-style local stack | 8 services up; Caddy front door; `/ready` DB/Redis/storage true |
| Caddy media path | upload succeeded; private presigned MinIO URL fetched through `:9002` returned HTTP 200 `image/png` |
| Caddy SSE | `/api/v1/map/events` streamed `retry` and connected |
| Production bootstrap | 3 DB tests for idempotent admin/city creation and boundary validation |
| Live GCP apply | **not executed** — no GCP credentials/project in this environment |

Not claimed: a real `terraform apply`, a Cloud Build trigger run, Let's Encrypt issuance, GCE startup-script execution
or a live production bootstrap. Those require an operator-supervised GCP run.

## Remaining blockers / not-yet-verified items

1. **Real Gemini smoke** not run because no API key was available. The code path is implemented and fails closed, but
   actual model availability/quality remains unverified here.
2. **Live OSMnx import** not run; optional dependency and Overpass network access were unavailable. The importer code and
   deterministic demo fixture are implemented.
3. **Official MinIO image pull** is blocked in this environment (Docker Registry denied `minio/minio`). The complete
   Compose stack was therefore validated with a local equivalent MinIO image override; normal environments with Docker
   Hub access should pull the official image. This is an environment blocker, not an application code blocker.
4. **Native Expo device run** was not executed because no Android/iOS emulator or device was available. Web/iOS/Android
   JS bundles and Expo Doctor passed; Expo Go’s on-device WebView, camera/file picker and cleartext HTTP behavior remain to
   be smoke-tested on a real device.
5. **Live GCP apply** was not executed; Terraform, Compose, Caddy and a local Caddy-fronted stack were validated, but the
   operator must verify IAM, Cloud Build GitHub connection, DNS/TLS issuance, VM startup and production bootstrap in the
   target project. This is a deliberate honesty constraint, not a claimed deployment.
6. Automated face/vehicle-plate redaction is intentionally not implemented; manual redacted replacement + approval is
   required.
7. No real external government channel exists/verified; external submission remains disabled by design.
8. No load/soak test of large OSM graphs, high SSE fan-out or AI throughput.
9. Compose frontend healthcheck initially failed because `localhost` resolved to IPv6 inside Nginx; fixed to `127.0.0.1`.
10. Canonical client bundle still includes a ~1.08 MB MapLibre chunk; lazy loading already separates it from the shell, and
    further manual chunking is a follow-up optimisation.
11. Expo is a WebView shell, not a duplicate native screen tree. This is a deliberate trade-off to keep one fully wired UI;
    native push notifications and platform-native map gestures are not implemented.
12. The GCP path is a single VM. Postgres/Redis/MinIO/Caddy are single points of failure and daily disk snapshots are not
    a substitute for tested logical database backups.

## Readiness assessment

- Prompt 2 readiness (from foundation): achieved after Stage 2; all listed tables, auth, lifecycle, privacy and MinIO
  foundation were implemented and tested.
- Prompt 3 readiness: achieved; AI pipeline, duplicate detection, routing rules, RAG and moderation are implemented and
  tested in fixture mode. Real Gemini smoke remains environment-gated.
- Prompt 4 readiness: achieved; deterministic graph, map/SSE, routing/impact and tests pass. Live OSM import remains
  environment-gated.
- Prompt 5 readiness: achieved; municipal workflow, adapters, priority, simulation, budget planning, verification,
  notifications and analytics pass automated tests.
- Further work should begin with Prompt 6 hardening rather than silently claiming unimplemented production integrations.

## 2026-12-03 — Cross-stack defect review and repairs

Reviewed the canonical client, alternate frontend, Expo shell, API/auth/task dispatch,
local Compose wiring, test isolation, CI and GCP deployment path. This workspace is a
source directory without `.git`; no remote branch or repository connection could be
verified. `gcloud` is not installed and no target project/repository was supplied.

Confirmed defects and changes:

- Backend login accepted a mismatched CSRF header; registration accepted a forged
  cookie/header pair. Regression tests reproduced HTTP 200/201 before repair; signed
  double-submit is now enforced on both routes, without binding login to an old session.
  Logout also clears cookies using the configured cookie domain.
- Production Celery dispatch failures left reports stuck at SUBMITTED. Failed enqueue
  attempts now persist AI_DISPATCH_FAILED and AI_FAILED, allowing the existing retry
  endpoint to create a fresh attempt. Verification enqueue failures also persist a visible
  advisory error without deciding the human verification outcome. Duplicate report task
  deliveries do not restart running or completed attempts.
- Test settings previously ignored TEST_DATABASE_URL in documented standalone migration
  commands, and the shell runner ignored dotenv credentials. Test mode now selects the
  dedicated DSN, requires a PostgreSQL database name ending in `_test`, and rejects
  conflicting explicit Alembic overrides. The runner and pytest read dotenv as data.
- Both local `.env` PostgreSQL URLs had credentials that did not match the running
  Compose database. Updated those local URLs from the running container configuration
  without printing credentials. No application tables were truncated or reset.
- The alternate frontend treated HTML proxy fallbacks as successful API data and had
  unassociated form labels. It now reports INVALID_RESPONSE and associates labels/hints
  with inputs, textareas and selects. Fixed the ambiguous browser-test heading selector.
- Account switches clear cached API data in both web applications. Canonical transport
  normalizes lowercase HTTP methods. Added client cache/transport regression coverage.
- GCP now uses an explicit Terraform-managed build identity for both GitHub triggers and
  manual builds, with Service Account User on the VM identity for OS Login. See
  https://docs.cloud.google.com/build/docs/securing-builds/configure-user-specified-service-accounts
  and https://docs.cloud.google.com/compute/docs/oslogin/set-up-oslogin .
- Startup no longer shell-traces metadata tokens; runtime secret files are created under
  umask 077. Cloud Build waits for a completed bootstrap marker, not an early deploy-script
  download. The application directory remains traversable for the unprivileged marker check.
- Deployments serialize with flock and promote release.env only after health checks pass.
  Mock-command tests verify failed pulls preserve the previous tag and successful releases
  promote the new tag. These are local bookkeeping tests, not a GCP deployment simulation.
- Added Git/Cloud Build exclusions for Terraform state, variables, local secrets and generated
  artifacts. CI now includes alternate frontend checks and both browser smoke suites.

Actual validation and commands:

- Baseline `./scripts/test-backend.sh` failed on PostgreSQL authentication. Created a separate
  empty `accessgrid_review_test` database in the existing PostgreSQL container and passed its
  DSN via TEST_DATABASE_URL using a temporary runner (credentials never written into source).
  Alembic applied `0001_extensions` and `1581d3d3fd1c` from empty successfully.
- Baseline backend: **92 passed, 1 skipped** (117.19 s). Added targeted CSRF/dispatch tests:
  all three failed before the fixes and passed afterward. Intermediate full suite after
  report/auth/isolation changes: **99 passed, 1 skipped** (131.06 s).
- `cd client && pnpm test`: **11 passed**; `pnpm build`: passed;
  `pnpm test:e2e`: **4 passed**. Build retains the known large MapLibre chunk warning.
- `cd frontend && npm test`: **6 passed**; `npm run build`: passed;
  `npm run e2e`: **2 passed**. Baseline E2E failed on ambiguous headings, then exposed
  the missing input-label association; both underlying causes were repaired.
- `cd client/expo && npx tsc --noEmit`: passed; `npx expo-doctor`: **20/20**;
  `npm run export:web` and `npm run export:native`: web/iOS/Android exports succeeded.
- `./deploy/gcp/validate.sh`: shell syntax, 2 release bookkeeping tests, Compose,
  HTTP/TLS Caddy, Terraform fmt/init/validate passed. Also rendered startup.sh.tftpl
  with Terraform console and checked the rendered shell with `bash -n` successfully.
- `backend/.venv/bin/python -m compileall -q backend/app backend/migrations`: passed.
- `docker compose build backend frontend`, subsequent backend rebuild, and
  `docker compose up -d --no-deps backend worker beat frontend`: succeeded.
  Existing database/Redis/MinIO volumes and containers were retained.
- Rebuilt live stack: `/ready` HTTP 200 with database/PostGIS/pgvector, Redis and MinIO
  healthy. Through port 8080: home, cities, issues and map HTTP 200; malformed-CSRF login
  HTTP 403; valid demo login/me/logout HTTP 200; signed-out me HTTP 401; SSE emitted retry.

Remaining limitations: no live GCP apply, Cloud Build trigger run, GitHub remote repair,
DNS/TLS issuance or native-device execution. Real Gemini remains unverified; fixture-mode
results are not real inference. Full GitHub Actions execution has not run. A failed rollout
can still leave partially updated containers after migrations; release bookkeeping is not
an automatic database rollback. Existing single-VM, official MinIO pull and bundle-size
limitations still apply. The running local stack uses the pre-existing MinIO image override.

Final verification after verification-dispatch coverage: **100 passed, 1 skipped in
121.85 s** using `backend/.venv/bin/python /tmp/accessgrid-review-tests.py`, which invokes
`./scripts/test-backend.sh` with the isolated review DSN. The skip is the real Gemini smoke.
Browser check against the rebuilt port-8080 client also passed demo login, dashboard
navigation and the issues page. Backend/worker/beat/frontend now run the rebuilt images;
backend and frontend report healthy.

## 2026-12-03 — Pune demo expansion and dynamic canonical maps

Implemented 28 additional fictional reports across 14 approximate Pune neighbourhood
anchors, 14 illustrative area boundaries and 14 demo transit destinations. Seeded
records carry `is_demo`; labels explicitly say DEMO. Seed refuses an existing
non-demo PUNE city and production mode. Existing records are preserved; no citywide
pedestrian graph or surveyed facility data is invented. No schema change was needed.

Added public API map configuration, area centroids and database summary counts;
added `include_demo=false` filtering and demo metadata on clusters. Canonical
client homepage counts, city/area navigation, map records and basemap options now
come from the API. Added lazy-loaded Leaflet, MapLibre fallback, street/satellite/
hybrid switching, geolocation, fit markers, fullscreen and MapLibre tilt. Overlays
persist across basemap changes. Satellite-age and demo-location notices are shown.
Mapbox raster streets/satellite styles appear only with a public `pk.` token;
secret tokens are rejected. Backend environment examples and GCP Terraform runtime
variables are documented. The alternate frontend retains its existing map widget;
new map features target the deployed canonical client and its Expo WebView.

Actual verification:
- Focused seed/API tests: 2 passed, including repeat-seed idempotency, summary counts,
  demo exclusion, area centroids and rejection of secret Mapbox tokens.
- Full isolated backend suite: 102 passed, 1 skipped in 125.32 seconds. The skipped
  test requires real Gemini. Existing migrations remain unchanged.
- Canonical client: 11 unit tests passed; TypeScript/build passed. MapLibre's existing
  large-chunk warning remains. Browser suite: 5 passed with isolated map API/tile
  fixtures; LIVE_MAP_TEST=1 map check against the running backend: 1 passed.
- Alternate frontend unit tests: 6 passed.
- GCP validate.sh: shell, release bookkeeping, Compose, Caddy and Terraform passed.
- Rebuilt backend/frontend images; restarted backend/worker/beat/frontend without
  replacing database, Redis or MinIO containers. Development seed added 28 issues
  and 14 destinations; a second run added zero issues/reports/destinations.
- Live /map/summary: 34 public reports, all DEMO, 17 areas, 18 destinations (retains
  six pre-existing demo reports). /ready passed database/PostGIS/vector, Redis, MinIO.

Limitations: no Mapbox token was supplied, so real Mapbox tiles remain unverified.
Esri/OSM tiles require external network access and provider availability. Imagery is
not live; tilt is not 3D terrain; demo locations/boundaries are illustrative. Routing
still uses the small existing demo graph. No GCP apply, remote repository connection
or production deployment was performed; workspace has no Git metadata. Gemini test
mode is not real inference. Mobile native-device interaction remains unverified.

Final visual check exposed a lazy-provider CSS collision: `.maplibregl-map` could
set the map surface to relative positioning and collapse its height. Added a
specific map-shell child sizing rule and a browser height regression assertion.
Re-ran canonical browser suite (5 passed), unit suite (11 passed), and Docker
TypeScript/build; rebuilt and restarted frontend. Alternate frontend build and
its 2 browser smoke tests also passed. A real port-8080 MapLibre browser check
reported no JavaScript exceptions; screenshots were inspected locally.

## 2026-12-03 — GitHub repository publication

Initialized local Git metadata on main for this previously unversioned workspace.
Prepared a private repository under jwrhw7tueydwtt7575g named accessgrid-ai.
Reviewed 289 source/configuration files (approximately 2.13 MiB): environment
files, dependency directories, generated builds and Terraform state are ignored.
Credential-pattern scanning found no private tokens, service-account credentials
or private keys in the upload. Checks against configured secret values matched
only existing documented development defaults in README/configuration code.
No application code changed during publication; prior validation results above
remain the latest application checks. Authentication uses the existing GitHub
CLI credential provider; credentials are not embedded in source or remote URLs.

GitHub publication succeeded to the private repository
https://github.com/jwrhw7tueydwtt7575g/accessgrid-ai on main. GitHub Actions started;
no completed cloud CI result is claimed here.

### Mapbox activation and proxy restart repair

Configured the user-supplied public Mapbox token only in ignored local .env.
Browser checks of Mapbox Streets and Satellite Streets both received HTTP 200
tiles. This supersedes the earlier missing-token limitation for local execution.
No token was committed. GCP runtime configuration has not been deployed.

Backend recreation exposed stale Nginx upstream DNS (frontend API HTTP 502).
Added a shared upstream zone and Docker DNS resolution with a ten-second validity
period, supported by the deployed Nginx 1.27.5. Reference:
https://nginx.org/en/docs/http/ngx_http_upstream_module.html#resolve .
Rebuilt frontend; nginx -t passed; canonical client tests: 11 passed.

## 2026-12-03 — Reduce repeated demo annotations

Removed repeated seed prefixes/suffixes from map list titles, neighbourhood/city
options and public report headings. Kept the single map DEMO notice and record
badges where records are displayed independently; underlying is_demo flags and
API data are unchanged. Renamed the map toggle to Include sample reports and
simplified redundant map captions/area headings. Only marked demo records have
presentation annotations stripped; real record titles remain untouched.
Validation: canonical 11 unit tests and 5 browser tests passed; alternate frontend
6 unit tests passed; TypeScript/production build passed (existing chunk warning).

## 2026-12-03 — Consolidate fictional-data disclosure

Per the user's accepted page-level-disclosure option, removed the canonical
client's DEMO badges, map banner, popup prefix and homepage demo labels. One
plain footer statement identifies fictional records and illustrative locations.
Underlying API flags, stored provenance, descriptions and reference IDs remain
unchanged. Include all records still controls inclusion of seeded reports.
Validation: 11 client unit tests, 5 browser tests and TypeScript/build passed;
existing bundle-size warning remains. This is a presentation-only change.

## 2026-12-04 — WCAG 2.2 AA accessibility pass on the canonical client

Scope: `client/` only. No backend, `frontend/`, Expo or deployment file changed. No schema change
and no migration. The accessibility work is presentation and client behaviour plus tests and docs.

### Findings and what was changed

Audited the canonical client against WCAG 2.2 AA. Six defects were found and fixed.

1. **Form-control borders failed 1.4.11 Non-text Contrast.** `--line`
   (`color-mix(in srgb, var(--teal) 17%, var(--paper))`) was measured at **1.26:1** against
   `--paper` and **1.35:1** against `--surface` in light mode, and 1.49:1 / 1.32:1 in dark mode,
   against a 3:1 requirement. Input, select, textarea, outline-button and map-toolbar borders were
   effectively invisible. Added a dedicated `--control` token at 70% teal, measured **3.08:1** and
   **3.29:1** (light) and **5.38:1** and **4.78:1** (dark). `--line` is retained for decorative
   panel dividers, which the criterion exempts; only boundaries that identify a control moved.
2. **The hero heading period failed 1.4.3.** `--accent` (`#ee8f17`) measured **2.29:1** on
   `--paper`, below the 3:1 large-text threshold. Added `--accent-text` (`#b45309`, **4.70:1**) for
   that glyph. `--accent` remains for the decorative region dot. Dark mode already passed at 8.52:1
   and reuses its existing value.
3. **No route carried its own page title (2.4.2).** Every route shared the static `index.html`
   title. Added a route title map in `client/src/a11y.tsx` that mirrors each visible `<h1>`, applied
   on first paint and on every navigation.
4. **Client-side navigation moved neither focus nor announcement (2.4.3, 4.1.3).** `Shell` scrolled
   to the top and nothing else. `RouteAnnouncer` now waits for the new `<h1>` through a
   `MutationObserver` (routes are lazy and render behind `Suspense`), focuses it, and announces
   `"<title>. Page loaded."` in a polite live region, with a 3s fallback announcement if the heading
   never arrives. The first page load deliberately does not steal focus.
5. **The confirmation dialog declared `aria-modal="true"` without honouring it (2.1.2, 2.4.3).** It
   took no focus, did not confine Tab, and dropped focus on close. Added `useFocusTrap`: initial
   focus, Tab and Shift+Tab wrapping, Escape, and focus restoration to the trigger. The dialog's
   separate Escape listener was removed as redundant. Added `aria-describedby` for the message.
6. **Field errors and submission failures were not programmatically associated (1.3.1, 3.3.1).**
   `FieldSpec.error` now sets `aria-invalid` and links the message via `aria-describedby`, chained
   after help text. `Form` moves focus to the error alert on failure. The required asterisk is
   `aria-hidden` so it no longer leaks into the accessible name; the native `required` attribute
   carries the state.

Also corrected: the mobile navigation disclosure dropped focus on the body when it closed
(`useFocusReturn` returns it to the toggle, and Escape inside the panel now does too, plus
outside-pointer dismissal); the skip link only moved the sequential focus starting point and left
`document.activeElement` on the body (`focusMain` makes the landmark programmatically focusable);
the map legend used `aria-label` on a generic `div`, which assistive technology ignores (now a
labelled `section` with `aria-hidden` swatches); and the report wizard, live-map result count and
pagination changed content with no announcement (all three now announce).

Two defects were found in the new code during browser testing and fixed before completion: a
temporal-dead-zone `ReferenceError` in `RouteAnnouncer` that crashed any route change, and an
over-broad path match in the new e2e API stub.

### Actual verification

Local toolchain note: the repository's suites need Node 24 (CI uses 24). The workstation has Node
22.13.1, where `undici@8.14.0` fails to load and `vitest` cannot start a worker. A portable Node
24.23.0 was used for every run below. `corepack prepare pnpm@12.3.4` failed with a signature-key
error, so pnpm 12.3.4 was installed through npm instead.

- Baseline before any change, to confirm the starting state: canonical client **11 unit tests
  passed**, `tsc --noEmit` passed, production build passed with the pre-existing MapLibre
  large-chunk warning.
- Canonical client unit suite after the change: **52 passed, 4 files** (11 pre-existing plus 41 new).
  jsdom emits a benign `HTMLCanvasElement.getContext` notice from axe-core probing for the
  contrast rule, which is disabled in that layer.
- Canonical client browser suite: **27 passed** (5 pre-existing plus 22 new accessibility tests),
  including axe scans of home, issues, routes, knowledge, login and register in both light and dark
  mode, the report wizard, dashboard and notifications under a stubbed citizen session, and the
  live map with the third-party canvas excluded.
- `tsc --noEmit` passed. Production build passed; the MapLibre large-chunk warning is unchanged and
  pre-existing.
- The contrast guard was verified to fail rather than pass vacuously: lowering `--control` from 70%
  to 30% in `client/src/styles.css` failed 4 tests across both themes; the file was restored and
  the suite returned to green.
- New dependencies: `axe-core@4.14.1` and `@axe-core/playwright@4.14.1` as devDependencies.
  `client/pnpm-lock.yaml` updated.

### Remaining limitations

No third-party accessibility audit and no assistive-technology user testing were performed; a clean
axe run is not conformance, and automated rules catch only a minority of real barriers. Reading
order, link purpose and error-message usefulness still need human review. The municipal and admin
workspaces (`/authority`, `/authority/issues/:id`, `/authority/optimization`, `/analytics`,
`/admin`) need a staff session and are not axe-scanned; they reuse covered primitives but their own
page markup is unverified. The MapLibre and Leaflet canvases are third-party and their keyboard
handling was not audited; map markers are not individually focusable, and the equivalent keyboard
paths are the issue list beside the map and typed coordinates in the route planner. The interface
remains English-only with `<html lang="en">` fixed, while the report language field still offers
Marathi and Hindi — a known gap. No accessibility statement page is published in the application.
The alternate `frontend/` directory and the Expo shell were not changed or tested in this stage. No
backend test run, Docker rebuild, GCP apply or deployment was performed, since no backend or
deployment file changed. Earlier limitations recorded above still apply.
