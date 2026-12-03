# ACCESSGRID AI — API Specification

Base URL: `http://localhost:8000/api/v1`
Interactive OpenAPI: `/docs`, schema at `/openapi.json`.
Operational probes: `GET /health`, `GET /ready` (not versioned).

## Conventions

- Content type: JSON unless noted.
- Timestamps: ISO 8601 UTC. Coordinates/locations: WGS84 `{ "lat": number, "lon": number }`.
- Authentication: HttpOnly session cookie `accessgrid_session` set by login/register.
- CSRF: obtain `GET /auth/csrf`, then send the signed token in both the `accessgrid_csrf` cookie (set by the server)
  and the `X-CSRF-Token` header on state-changing requests. Login/register use signed double-submit only; all other
  cookie-authenticated mutations are bound to the session.
- Pagination: `page` (1-based) and `page_size`; responses use
  `{ "items": [...], "pagination": { "page", "page_size", "total", "total_pages", "has_next" } }`.
- Errors:

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Request validation failed",
    "details": [{ "field": "body.email", "message": "...", "type": "value_error" }],
    "request_id": "..."
  }
}
```

Common codes: `VALIDATION_ERROR`, `UNAUTHORIZED`, `FORBIDDEN`, `NOT_FOUND`, `CONFLICT`, `CSRF_FAILED`,
`RATE_LIMITED`, `LOCATION_UNVERIFIED`, `NO_GRAPH_DATA`, `NO_NEARBY_GRAPH_NODE`, `INVALID_STATUS_TRANSITION`,
`HUMAN_VERIFICATION_REQUIRED`, `AI_DISABLED`, `AI_UNAVAILABLE`, `AI_INVALID_OUTPUT`, `EXTERNAL_SUBMISSION_DISABLED`.

## Authentication

| Method | Path | Access | Description |
|---|---|---|---|
| GET | `/auth/csrf` | public | Issue/refresh signed CSRF token; also binds to an existing session |
| POST | `/auth/register` | public | Citizen registration. Extra/role fields rejected. |
| POST | `/auth/login` | public | Argon2 login, new server session |
| POST | `/auth/logout` | authenticated | Revoke current session |
| GET | `/auth/me` | authenticated | Roles, officer scope, mobility profiles |
| PUT | `/auth/mobility-profile` | authenticated | Configure profile/preference; optional default |

`POST /auth/register`

```json
{ "email": "citizen@example.com", "password": "StrongPassword!123", "full_name": "Citizen Name", "mobility_profile": "WHEELCHAIR" }
```

Rate limiting applies per IP + hashed email for auth endpoints. Unknown users and bad passwords return the same
`INVALID_CREDENTIALS` message.

## Citizen reports

| Method | Path | Access | Description |
|---|---|---|---|
| POST | `/reports` | citizen | Create draft report (optional location/media) |
| GET | `/reports/me` | authenticated | Paginated own reports |
| GET | `/reports/{id}` | owner/staff in scope | Report, private media metadata, latest analysis |
| PATCH | `/reports/{id}` | owner, editable status | Update description/language/location/media |
| POST | `/reports/{id}/submit` | owner | Validate location, queue AI analysis |
| POST | `/reports/{id}/media` | owner | Multipart private upload |
| GET | `/reports/{id}/draft` | owner/staff in scope | Strict AI draft, disclaimers, duplicates, routing |
| PATCH | `/reports/{id}/draft` | owner | Correct primary observation; revalidate taxonomy and re-run duplicates |
| GET | `/reports/{id}/duplicate-candidates` | owner/staff in scope | Hybrid duplicate suggestions |
| POST | `/reports/{id}/confirm` | owner | Accept (create/link issue) or withdraw |
| POST | `/reports/{id}/analyze` | owner | Retry after visible `AI_FAILED` |

Submission example:

```json
{
  "description": "[TEST:pothole] Large pothole near the school gate",
  "language": "en",
  "location": { "lat": 18.51, "lon": 73.81 },
  "address_text": "Test road, Pune",
  "gps_consent": true
}
```

Confirmation:

```json
{ "accept": true, "duplicate_issue_id": "optional-public-issue-uuid", "note": "Confirmed" }
```

Reports are distinct from consolidated issues. Linked reports are preserved with their own media and timestamps;
confirming a duplicate increments the issue's evidence/confirmation counts only once per confirming account.

Media privacy: `POST /reports/{id}/media` accepts `file` (image/video/audio), validates MIME and size, verifies image
decoding, stores under a server-generated key, and creates a PRIVATE record. Accepted image types: JPEG/PNG/WebP/HEIC;
video MP4/QuickTime/WebM; audio MPEG/WAV/OGG/MP4/WebM. Max 25 MB per file, max 6 files/report.

## Media access

| Method | Path | Access | Description |
|---|---|---|---|
| GET | `/media/{id}` | owner/staff or approved | Media metadata |
| GET | `/media/{id}/url` | owner/staff | Short-lived private download URL |
| GET | `/media/{id}/url?public=true` | public | Short-lived URL only if approved |

## Public issues, map and live events

| Method | Path | Access | Description |
|---|---|---|---|
| GET | `/issues` | public | Public issues with filters/pagination/search/bbox |
| GET | `/issues/{id}` | public | Detail, timeline, approved media, hazards |
| GET | `/issues/{id}/timeline` | public | Resolution/status history |
| POST | `/issues/{id}/confirm` | citizen | One confirmation per user, increments count |
| GET | `/issues/{id}/mobility-impact` | public | Deterministic mobility-impact model |
| GET | `/map/issues` | public | GeoJSON FeatureCollection; bbox/category/severity/status; clustering |
| GET | `/map/issues/{id}` | public | Map detail (same public contract) |
| GET | `/map/events` | public | SSE stream; `Last-Event-ID` supported; heartbeat; `issue.*` only |
| GET | `/map/destinations` | public | Essential destinations GeoJSON |
| GET | `/map/infrastructure` | public | Pedestrian edges GeoJSON with condition/verification |
| POST | `/routes/plan` | public | Profile-aware route, baseline, alternative, explanation |
| POST | `/routes/alternatives` | public | Recommended + distinct alternatives |
| GET | `/areas/{ward_id}/accessibility-summary` | public | Modelled ward coverage per profile |

Map issue properties include: category, subcategory, approved title, severity, status, confirmation count,
last-verified timestamp, evidence freshness, first-reported time, address, approved public media and `is_demo`.
No reporter identity or private fields are exposed.

Route request:

```json
{
  "origin": { "lat": 18.50, "lon": 73.80 },
  "destination": { "lat": 18.5045, "lon": 73.808 },
  "profile": "WHEELCHAIR",
  "preferences": { "avoid_stairs": true, "avoid_unverified": false }
}
```

Response includes `recommended`, `baseline`, `alternative`, snap distances, `no_route_reason`, segment cost factors,
known obstacles, avoided barriers, unknown-condition segments and safety disclaimers. A no-compatible-route response
never invents a path.

SSE example:

```
retry: 3000
id: 1760000000000-42
event: issue.resolved
data: {"event":"issue.resolved","issue_id":"...","public_reference":"AGI-2026-...","status":"RESOLVED",...}
```

## Government structure

| Method | Path | Access | Description |
|---|---|---|---|
| GET | `/cities` | public | Configured cities |
| GET | `/wards` | public | Paginated city wards |
| GET | `/departments` | public | Active departments (no private contacts) |

## Municipal authority

| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/authority/issues` | staff | Scoped issues; filters for status/category/severity/dept/ward/jurisdiction, `assigned_to_me`, `sla_overdue`, search |
| GET | `/authority/issues/{id}` | staff | Full internal detail: reporter emails, private media metadata, timeline reasons, comments, edge links |
| POST | `/authority/issues/{id}/assign` | admin | Assign officer + internal SLA target; department/jurisdiction checks |
| GET | `/authority/assignments/me` | authenticated officer | Own assignments |
| POST | `/authority/assignments/{id}/respond` | assigned officer | Accept (→ACKNOWLEDGED) or reject (→PUBLISHED) with reason |
| POST | `/authority/issues/{id}/transition` | staff | Validated status transition; resolution requires prior human verification |
| POST | `/authority/issues/{id}/comments` | staff | Internal/public-visibility comment |
| POST | `/authority/issues/{id}/link-report` | admin | Manual merge (DUPLICATE/EVIDENCE/MANUAL) |
| DELETE | `/authority/issues/{id}/link-report/{report_id}` | admin | Manual unmerge (primary report protected) |
| GET | `/authority/officers` | admin | City-scoped active officers |
| POST | `/authority/issues/{id}/evidence` | staff | Multipart completion evidence; moves to verification |
| POST | `/authority/issues/{id}/progress-evidence` | staff | Private progress evidence; no status change |
| GET | `/authority/issues/{id}/verifications` | staff | Verification events and AI advisory output |
| POST | `/authority/verifications/{id}/decide` | admin | Human outcome; submitter cannot verify own evidence |
| POST | `/authority/verifications/{id}/reanalyze` | staff | Retry AI comparison |
| GET | `/authority/issues/{id}/priority?persist=` | staff | Deterministic priority breakdown |
| POST | `/authority/issues/{id}/priority/override` | admin | Manual score + mandatory reason |
| POST | `/authority/issues/{id}/request-info` | staff | Request more information; notifies reporters |
| POST | `/authority/issues/{id}/edge-links/{link_id}/decision` | admin | Explicitly confirm/reject an ambiguous issue↔pedestrian-edge match; only CONFIRMED links affect routing |
| PATCH | `/authority/issues/{id}` | admin | Correct severity/location/metadata with mandatory reason; location changes re-run edge matching and emit public SSE events |
| GET | `/authority/sla-summary` | admin | Active/overdue/pending/accepted assignment counts |
| POST | `/authority/repair-candidates` | admin | Candidate with optional user-provided cost; source required with cost |
| GET | `/authority/repair-candidates` | admin | Scoped candidates |
| POST | `/authority/simulations` | admin | Isolated repair simulation on graph copy |
| GET | `/authority/simulations` / `/{id}` | admin | Stored simulations |
| POST | `/authority/repair-plans` | admin | Budget-constrained plan with baselines/solver status |
| GET | `/authority/repair-plans` / `/{id}` | admin | Stored plans |
| POST | `/authority/repair-plans/{id}/approve` | admin | Mark DRAFT plan APPROVED |
| POST | `/authority/issues/{id}/external-submissions` | admin | Create internal/document/external-tracked submission record |
| GET | `/authority/issues/{id}/external-submissions` | staff | Submission history |
| PATCH | `/authority/external-submissions/{id}` | admin | Record ACKNOWLEDGED/FAILED; manual SUBMITTED is rejected |
| GET | `/authority/issues/{id}/complaint-document` | staff | PDF download with internal-document notice |

Government channel semantics:

- `INTERNAL_PORTAL` → `READY_FOR_SUBMISSION`; explicitly internal, not an external submission.
- `COMPLAINT_DOCUMENT` → `READY_FOR_SUBMISSION`; download is not proof of submission.
- `EXTERNAL_CHANNEL` → requires configured verified URL/token; if absent returns 409 `EXTERNAL_SUBMISSION_DISABLED`.
  Only a successful configured adapter response can set `SUBMITTED`.

## Moderation

| Method | Path | Role | Description |
|---|---|---|---|
| POST | `/moderation/issues/{id}/decision` | admin | Approve publication (optional media IDs) or reject with reason |
| POST | `/moderation/issues/{id}/duplicate` | admin | Mark duplicate with reason |
| POST | `/moderation/media/{id}` | admin | Approve/reject public media copy |
| POST | `/moderation/media/{id}/redacted-upload` | admin | Replace with manually redacted copy before approval |

## Administration

| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/admin/users` | platform admin | Paginated users, role filter |
| POST | `/admin/officers` | municipal/platform admin | Controlled provisioning; password policy; scope checks |
| GET | `/admin/officers` | admin | City-scoped officers |
| GET | `/admin/audit-logs` | platform admin | Filter by action/entity/actor |
| POST | `/admin/knowledge/documents` | platform admin | Multipart PDF/text ingestion with provenance/source URL |
| GET | `/admin/knowledge/documents` | platform admin | Ingested documents + chunk counts |

## Knowledge and AI

| Method | Path | Access | Description |
|---|---|---|---|
| GET | `/knowledge/search?q=` | public | Source-backed extractive answer + citations; insufficient evidence is explicit |
| GET | `/ai/status?probe=` | staff | Mode/model/configuration; `probe=true` runs a real connectivity check for platform admins |
| GET | `/ai/runs/{run_id}` | staff in report scope | Analysis run status/output/error |

## Notifications and analytics

| Method | Path | Access | Description |
|---|---|---|---|
| GET | `/notifications` | authenticated | Paginated in-app notifications, unread filter |
| GET | `/notifications/unread-count` | authenticated | Unread badge |
| POST | `/notifications/{id}/read` | owner | Mark one read |
| POST | `/notifications/read-all` | authenticated | Mark all read |
| GET | `/analytics/summary` | admin | Totals, status/severity/category counts, rates |
| GET | `/analytics/categories` | admin | Active issues by category/subcategory |
| GET | `/analytics/jurisdictions` | admin | Ward-level workload |
| GET | `/analytics/departments` | admin | Department workload/assignment counts |
| GET | `/analytics/resolution-times` | admin | Average hours by category |
| GET | `/analytics/hotspots` | admin | Severity-weighted ward hotspots |
| GET | `/analytics/budget-utilization` | admin | Plans, budget, estimated cost, utilisation |
| GET | `/analytics/accessibility-improvements` | admin | Recorded verification vs simulated benefits |

Analytics accept `include_demo=false` by default and separate real recorded data from synthetic/simulated outcomes.

## AI draft output (contract summary)

`GET /reports/{id}/draft` returns `analysis_status`, `mode`, `draft`, duplicate candidates, routing and disclaimers.
Each observation contains only supported fields; there are deliberately no fields for coordinates, repair costs,
dimensions, affected population counts, legal violations or department contacts. `confidence` is `LOW|MEDIUM|HIGH`
(not a probability). Verification comparison output can only suggest an outcome and must have
`can_certify_accessibility=false`; the issue remains pending a human decision.

## Status codes

- `200/201` success; `401` missing/invalid session; `403` role/CSRF/scope; `404` not found or intentionally hidden;
  `409` conflicts/disabled integrations; `422` validation/business rule; `429` rate limited; `503` dependency/AI
  unavailable. `GET /ready` returns `200 ok` or `503 degraded` with per-dependency checks.

### Public map presentation configuration

- `GET /api/v1/map/config`: database-selected default city/centre, DEMO flag,
  permitted basemaps and imagery notice. Only `MAPBOX_PUBLIC_TOKEN` is exposed;
  secret (`sk.`) tokens are rejected at startup.
- `GET /api/v1/map/places?city_id=...`: up to 200 named areas with boundary
  centroids and `is_demo`. Demo boundaries are illustrative, not municipal wards.
- `GET /api/v1/map/summary?city_id=...`: public report totals, separate demo and
  non-demo counts, resolved reports, areas and destinations from the database.
- `GET /api/v1/map/issues?include_demo=false`: excludes synthetic reports.
  Existing viewport/category/severity/status/area filters remain supported.
