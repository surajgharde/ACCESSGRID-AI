# ACCESSGRID AI — Technical Requirements

## 1. Locked runtime versions

Selected and verified in the development container (Python 3.12.3, Node 24.21.0, Docker 29.10).

Backend (`backend/requirements.txt`):

| Package | Version |
|---|---|
| fastapi | 0.165.0 |
| pydantic | 2.14.4 |
| pydantic-settings | 2.16.3 |
| SQLAlchemy | 2.1.9 |
| asyncpg | 0.32.0 |
| alembic | 1.20.1 |
| GeoAlchemy2 | 0.21.0 |
| pgvector | 0.5.1 |
| google-genai | 3.6.1 |
| celery | 5.7.0 |
| redis | 8.2.0 |
| boto3 | 1.44.17 |
| argon2-cffi | 25.1.0 |
| networkx | 3.7 |
| shapely | 2.2.0 |
| pillow | 13.0.0 |
| reportlab | 5.1.3 |
| pypdf | 7.2.0 |
| uvicorn | 0.55.0 |

Testing: pytest 9.2.0, pytest-asyncio 1.5.0, moto 5.2.6. Optional geospatial import:
`backend/requirements-geo.txt` (OSMnx 2.2.0).

Canonical client (`client/package.json`): React 19.3, Vite 8.4, TypeScript 5.7, React Router 7.18, TanStack Query
5.108, MapLibre GL 6.20, Tailwind CSS 4.3, Vitest 5.1, Playwright 1.65. Expo shell
(`client/expo/package.json`): Expo SDK 58.1, React Native 0.88, Expo StatusBar, safe-area-context, AsyncStorage,
react-native-webview 14.0, expo-build-properties.

Database images: custom `infrastructure/docker/Dockerfile.db` based on
`postgis/postgis:16-3.4-alpine` with `postgresql-pgvector` files installed into the active PostgreSQL paths.
Verified extensions: PostGIS 3.4.3, pgvector 0.6.2.

## 2. Repository layout

```
accessgrid-ai/ (repository root)
├── backend/
│   ├── app/{api,core,models,schemas,repositories,services,ai,geo,routing,optimization,verification,security,workers}
│   ├── migrations/
│   ├── tests/
│   ├── requirements*.txt
│   ├── alembic.ini
│   └── Dockerfile
├── client/
│   ├── src/                 canonical web client
│   ├── expo/                Expo Go native WebView shell
│   ├── e2e/
│   ├── Dockerfile
│   └── package.json
├── frontend/                earlier alternate frontend (not built by Compose)
├── infrastructure/{docker,nginx,gcp}  GCP Terraform
├── deploy/gcp/          Cloud Build, production Compose, Caddy, VM scripts
├── scripts/
├── datasets/
├── docs/
├── .github/workflows/
└── project documentation
```

Decision: the repository root is the working directory (`gcp/`) rather than nesting
`accessgrid-ai/`. This avoids a redundant path level; all documented commands run from the root.

## 3. Runtime components

| Component | Responsibility |
|---|---|
| FastAPI backend | versioned REST API, auth, SSRF-safe adapters, OpenAPI |
| PostgreSQL + PostGIS | transactional records, spatial boundaries, geography graph, vector embeddings |
| Redis | auth rate limiting, SSE stream, Celery broker/results |
| Celery worker + beat | AI analysis, verification comparison, outbox dispatch |
| MinIO (S3 API) | private raw media, approved public media copies |
| Nginx | static frontend, API proxy, SSE-safe long-lived connection |
| Caddy (GCP path) | TLS termination, security headers, SSE-safe proxy, media host |
| Cloud Build + Artifact Registry (GCP path) | repo-connected image build/push and IAP deploy |
| Gemini gateway | multimodal structured analysis, embeddings, comparison |
| NetworkX routing | profile-aware pedestrian routing and deterministic graph analysis |

## 4. Data model summary

39 application tables in one initial migration (revision `1581d3d3fd1c`), after extension revision
`0001_extensions`.

- Identity: roles, users, user_roles, sessions, mobility_profiles, login_attempts.
- Government structure: cities, wards, jurisdictions, departments, department_issue_rules, officers.
- Reporting: reports, report_media, ai_analysis_runs, issues, issue_report_links, issue_confirmations,
  issue_assignments, issue_status_history, issue_comments, verification_events, external_submissions.
- Geospatial: graph_nodes, graph_edges, infrastructure_assets, issue_edge_links, essential_destinations,
  route_snapshots.
- Repair intelligence: repair_candidates, simulation_results, repair_plans, repair_plan_items.
- Knowledge and operations: knowledge_documents, knowledge_chunks, notifications, background_jobs,
  outbox_events, audit_logs, plus system tables.

Requirements enforced by database constraints where possible: UUID primary keys, UTC timestamps, unique constraints,
foreign keys with explicit deletion behaviour, CHECK constraints (media size, costs, confidence, counts, edge length,
statuses, comment visibility), partial unique active assignment, GiST spatial indexes, HNSW vector indexes, enum-backed
CHECK constraints, and explicit retention/deletion behaviour.

## 5. API

All application endpoints are under `/api/v1`, versioned and documented in OpenAPI at `/docs` and
`/openapi.json`. `/health` and `/ready` are unversioned operational probes. See `API_SPECIFICATION.md`.

## 6. AI contracts

`AnalysisRequest` carries description, language, address, media payloads and untrusted RAG context. Strict
`AIAnalysisOutput` includes:

- one to five observations: category/subcategory taxonomy, title, description, visible evidence, severity,
  severity rationale, affected mobility profiles, temporary/persistent/unknown duration, possible hazards,
  recommended investigation, suggested department category, qualitative confidence, uncertainty notes,
  missing information, evidence references, human-review flag;
- primary observation index, detected language, translated description, location notes, moderation flags,
  overall human-review flag, uncertainty summary and model notes.

Explicitly impossible fields: coordinates, dimensions, costs, affected citizen counts, legal violations and department
contact details. `extra="forbid"` rejects invented fields. Verification output cannot set
`can_certify_accessibility=true`.

## 7. Issue lifecycle

`SUBMITTED → AI_PROCESSING → PENDING_CITIZEN_CONFIRMATION → PENDING_REVIEW → PUBLISHED → ASSIGNED →
ACKNOWLEDGED → IN_PROGRESS → RESOLUTION_SUBMITTED → VERIFICATION_PENDING → RESOLVED`, plus `REOPENED`,
`REJECTED`, `DUPLICATE`. Transitions are allow-listed by role; system-only transitions are explicit; every transition
records previous status, new status, actor, role, reason, evidence and timestamp. Resolution requires a human
verification event.

## 8. Non-functional requirements

- **Security**: Argon2id, HttpOnly session cookie, signed double-submit CSRF bound to session, rate limits,
  RBAC + city/department isolation, private media default, audit trail.
- **Privacy**: no reporter identity on public endpoints; raw media signed URLs only to owners/staff; approved public
  media only after moderation.
- **Reliability**: health/readiness, outbox notifications with idempotent keys, Celery retries for outbox, visible AI
  failures with retry, idempotent confirmations/one per user, route snapshots.
- **Explainability**: route cost factors, segment-level issues, unknown segments; priority component breakdown and
  weights; simulation assumptions; plan solver status and baselines.
- **Performance**: bounded map queries and clustering, pagination, indexed queries, route graph loading per request for
  the pilot dataset; measured pilot route timing is recorded in `BUILD_PROGRESS.md`.
- **Accessibility**: responsive Tailwind UI, semantic labels, keyboard-usable controls, visible status/severity text.

## 9. Environment configuration

See `.env.example`. Critical variables: `DATABASE_URL`, `TEST_DATABASE_URL`, `REDIS_URL`, `SECRET_KEY`,
`AI_MODE`, `GEMINI_API_KEY`, `GEMINI_MULTIMODAL_MODEL`, `GEMINI_EMBEDDING_MODEL`, `S3_*`, `TASK_DISPATCH`,
`ALLOWED_ORIGINS`, `DEMO_PASSWORD`, and government adapter configuration.

Production guards: default development secret, insecure cookies, `AI_MODE=test/demo`, and memory storage are rejected.

## 10. Testing

- Backend: pytest against an isolated PostgreSQL test database (`accessgrid_test`), never the development DB.
  Coverage includes migrations/extensions, auth/CSRF/rate limits, role escalation, isolation, lifecycle transitions,
  geospatial validation, pagination, public privacy, media authorization, AI structured outputs/failure modes,
  duplicates, RAG, routing profiles, barriers, impact, simulation isolation, dependency planning, budget constraints,
  evidence verification, notifications, audit, government adapters and analytics.
- Canonical client: Vitest for deterministic utilities/behaviour, Playwright browser smoke tests, and an Expo shell
  validated with TypeScript, Expo Doctor and web/iOS/Android bundle exports.
- Real Gemini smoke test is conditional on credentials and is skipped when absent; results are reported honestly.
- MinIO integration smoke test is recorded separately from unit tests.
- GCP deployment assets are checked with `terraform fmt/validate`, `docker compose config`, Caddy config
  validation and a local Compose run through Caddy. No live GCP project was available for `terraform apply`.

## 11. Known limitations

- Government integration is deliberately limited to the internal portal, document export and a disabled external
  framework until a verified official channel/authorization/contract exists.
- Automated face/vehicle-plate redaction is not claimed; manual redacted replacement + approval is required.
- OSM pedestrian attributes are incomplete; missing values stay unknown. Import requires optional OSMnx dependency and
  network access.
- The graph pilot is small; alternatives are generated with bounded penalty re-runs, not a full k-shortest-path study.
- Expo Go uses a native WebView over the canonical web app rather than a separate native screen tree. Native device launch
  was not available in this environment; JS bundles were validated, not a physical-device flow.
- Exact repair optimisation runs exhaustive subsets only for small candidate sets; larger sets use bounded greedy
  selection and are labelled approximate.
- Real Gemini output quality/availability depends on the configured key and model; no API key is committed.
- The GCP path is a single VM, not HA. Postgres, Redis, MinIO, Caddy and the VM are single points of failure;
  daily disk snapshots are crash-consistent and do not replace tested logical database backups.
