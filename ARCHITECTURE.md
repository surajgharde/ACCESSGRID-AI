# ACCESSGRID AI — System Architecture

## 1. Architecture overview

```mermaid
flowchart LR
    subgraph Clients
        C[Citizen web app]
        A[Authority web app]
        P[Public visitor]
    end

    subgraph Edge
        N[Nginx\nstatic + reverse proxy]
    end

    subgraph API
        F[FastAPI /api/v1]
        AUTH[Auth + RBAC + CSRF]
        ORCH[Domain services]
        AI[Gemini gateway]
        GEO[PostGIS / routing / impact]
        SIM[Repair optimisation]
    end

    subgraph Workers
        CW[Celery worker]
        CB[Celery beat]
    end

    subgraph Data
        PG[(PostgreSQL 16\nPostGIS + pgvector)]
        RD[(Redis\nrate limits, SSE, broker)]
        MO[(MinIO\nprivate + public media)]
    end

    G[Google Gemini]

    C --> N
    A --> N
    P --> N
    N --> F
    F --> AUTH
    F --> ORCH
    F --> GEO
    F --> SIM
    ORCH --> AI
    AI --> G
    F --> PG
    F --> RD
    F --> MO
    CW --> PG
    CW --> MO
    CW --> G
    CB --> RD
    ORCH --> PG
    GEO --> PG
    SIM --> PG
    RD -. SSE .-> N
```

Key decisions:

- **One monorepo** containing backend, frontend, infrastructure, scripts, datasets and documentation.
- **PostgreSQL is the source of truth**; Redis is not used for authoritative state.
- **AI is advisory**: all Gemini output passes strict validation and deterministic business services decide routing,
  lifecycle, priority, simulation and verification.
- **Transactional outbox** for notifications and public events, with Celery beat as a recovery worker.
- **MinIO via S3 API** with separate private raw and approved public object namespaces.

## 2. Report submission workflow

```mermaid
sequenceDiagram
    actor Citizen
    participant API
    participant Storage as MinIO
    participant DB as PostgreSQL
    participant Worker as Celery/AI
    participant Mod as Moderator

    Citizen->>API: POST /reports (description, language, location)
    API->>DB: create DRAFT report
    Citizen->>API: POST /reports/{id}/media (multipart)
    API->>Storage: store private object (server-generated key)
    API->>DB: report_media PRIVATE
    Citizen->>API: POST /reports/{id}/submit
    API->>DB: report SUBMITTED + AI run PENDING
    API-->>Worker: enqueue analysis
    Worker->>Storage: download private media (real mode)
    Worker->>DB: load verified civic knowledge (pgvector)
    Worker->>Worker: Gemini structured analysis
    Worker->>DB: validate output + duplicates + jurisdiction routing
    Worker->>DB: run SUCCEEDED; report PENDING_CITIZEN_CONFIRMATION
    Citizen->>API: PATCH /reports/{id}/draft (corrections)
    Citizen->>API: POST /reports/{id}/confirm
    API->>DB: create issue PENDING_REVIEW (or link duplicate)
    Mod->>API: POST /moderation/issues/{id}/decision
    API->>DB: issue PUBLISHED; optional media approval
    API-->>Citizen: notification; public SSE event
```

Failure path: analysis failure sets `ai_analysis_runs.status=FAILED`, `reports.status=AI_FAILED`, exposes the error
and allows an owner-initiated retry. Real mode never falls back to fixtures.

## 3. Government complaint lifecycle

```mermaid
stateDiagram-v2
    [*] --> PENDING_REVIEW
    PENDING_REVIEW --> PUBLISHED: moderation approves
    PENDING_REVIEW --> REJECTED: moderation rejects
    PENDING_REVIEW --> DUPLICATE: moderation marks duplicate
    PUBLISHED --> ASSIGNED: admin assigns officer
    PUBLISHED --> REJECTED: admin
    PUBLISHED --> DUPLICATE: admin
    ASSIGNED --> ACKNOWLEDGED: officer accepts
    ASSIGNED --> PUBLISHED: officer rejects assignment
    ACKNOWLEDGED --> IN_PROGRESS: officer starts
    IN_PROGRESS --> RESOLUTION_SUBMITTED: completion evidence
    RESOLUTION_SUBMITTED --> VERIFICATION_PENDING: evidence verified queue
    RESOLUTION_SUBMITTED --> IN_PROGRESS: evidence withdrawn
    VERIFICATION_PENDING --> RESOLVED: human VERIFIED_RESOLVED
    VERIFICATION_PENDING --> IN_PROGRESS: PARTIALLY_RESOLVED
    VERIFICATION_PENDING --> REOPENED: NOT_RESOLVED
    VERIFICATION_PENDING --> VERIFICATION_PENDING: INSUFFICIENT_EVIDENCE
    RESOLVED --> REOPENED: citizen/admin reopens
    REOPENED --> ASSIGNED
    REOPENED --> PUBLISHED
    REOPENED --> IN_PROGRESS
    REJECTED --> [*]
    DUPLICATE --> [*]
```

System-only transitions (`SUBMITTED/AI_PROCESSING` → draft states) are never exposed to user roles. A generic
administrator transition to `RESOLVED` is rejected unless a completed human verification exists.

## 4. AI processing pipeline

```mermaid
flowchart TD
    A[Report media + citizen text] --> B[Validate media/MIME/size]
    B --> C[Store private object]
    C --> D[Celery AI analysis job]
    D --> E{AI_MODE}
    E -->|real| F[Gemini multimodal call\nbounded timeout + retries]
    E -->|test/demo| G[Deterministic offline fixture\nlabelled AI_MODE]
    E -->|disabled| H[Visibly fail AI_DISABLED]
    F --> I[Validate AIAnalysisOutput\nstrict schema]
    G --> I
    I --> J[PostGIS jurisdiction match]
    J --> K[Candidate duplicate search\nradius + category + pgvector + pHash]
    K --> L[Department rule resolution]
    L --> M[pgvector civic RAG retrieval\nsource citations]
    M --> N[Persist run + structured draft\nreport PENDING_CITIZEN_CONFIRMATION]
    N --> O[Citizen correction + confirmation]
    O --> P[Issue PENDING_REVIEW]
    I -->|invalid| Q[Record failure + retryable]
```

Prompt injection handling: system prompt forbids following instructions in media/documents; retrieved chunks are always
framed as untrusted data; output schemas make costs/coordinates impossible; user corrections are stored and revalidated.

## 5. Live map update workflow

```mermaid
sequenceDiagram
    participant Svc as Domain service
    participant Outbox as outbox_events
    participant Celery as Celery worker/beat
    participant Redis as Redis Stream
    participant SSE as /map/events
    participant Browser as MapLibre client

    Svc->>Outbox: insert public_event payload (same transaction)
    Svc->>Celery: schedule outbox event after commit
    Celery->>Redis: XADD accessgrid:public_events
    Browser->>SSE: EventSource (Last-Event-ID)
    SSE->>Redis: XREAD from cursor
    Redis-->>SSE: events
    SSE-->>Browser: id/event/data
    Browser->>Browser: upsert marker / refetch map
```

- Event IDs are Redis Stream IDs; browser `EventSource` reconnects and sends `Last-Event-ID`.
- Only `issue.*` public event types are forwarded; report and user events never cross the public stream.
- If Redis is unavailable, an in-process broker is used for local development and the readiness endpoint reports
  degraded Redis. Redis is required in production.

## 6. Pedestrian routing

```mermaid
flowchart LR
    O[Origin/destination WSGS84] --> S[Snap to nearest graph node]
    S --> L[Load city graph from PostGIS]
    L --> P[Load confirmed issue-edge links\nactive statuses only]
    P --> H[Apply profile hard barriers]
    H --> W[Edge cost = length × condition × uncertainty × issue penalties]
    W --> D[Dijkstra over weighted graph]
    D --> R[Recommended route + explanation]
    L --> B[Distance baseline]
    R --> C[Compare barriers avoided and unknowns]
    B --> C
    W --> A[Penalty re-run alternatives]
    A --> R2[Alternative route if distinct]
```

Hard barriers include stairs for wheelchair/stroller, known narrow widths, missing ramps at crossings, impassable
edges, active blocked crossings/road obstructions, and profile-specific high-severity footpath defects. Unknown ramp,
width or surface values are **soft** penalties and are listed as unknown; they are not assumed safe.

## 7. Repair simulation workflow

```mermaid
flowchart TD
    A[Candidate repair IDs] --> B[Load city graph once]
    B --> C[Copy graph - operational graph untouched]
    D[Confirmed issue-edge links] --> C
    C --> E[Apply hypothetical repairs in copy:\nremove issue links, restore condition/ramp]
    E --> F[Sample deterministic origins near repairs]
    F --> G[Reachable destinations / restored O-D pairs / detours\nper mobility profile]
    G --> H[Union-based benefit score - no double counting]
    H --> I{Solver size}
    I -->|<= exact limit| J[Exhaustive subset evaluation\nOPTIMAL_EXACT_SMALL_SET]
    I -->|> exact limit| K[Greedy marginal benefit/cost\nAPPROXIMATE_GREEDY_MARGINAL]
    J --> L[Compare severity-first and cost-benefit baselines]
    K --> L
    L --> M[Persist plan + assumptions + solver status]
```

Repair costs are never inferred. Candidates without a user-provided cost are excluded from budget optimisation and
listed explicitly. The union simulation naturally prevents double-counting overlapping repairs; synergy is reported
when the combined benefit exceeds the sum of individual benefits.

## 8. Verification workflow

```mermaid
sequenceDiagram
    actor Officer
    participant API
    participant DB
    participant Worker
    participant Verifier

    Officer->>API: POST /authority/issues/{id}/evidence
    API->>DB: private media + verification event PENDING
    API->>DB: status RESOLUTION_SUBMITTED → VERIFICATION_PENDING
    Worker->>DB: load before/after evidence
    Worker->>Worker: Gemini comparison (advisory)
    Worker->>DB: ai_output suggested outcome; outcome stays PENDING
    Verifier->>API: POST /authority/verifications/{id}/decide
    alt VERIFIED_RESOLVED
        API->>DB: event outcome + issue RESOLVED
        API->>DB: update linked edges verified; route graph excludes resolved issue
    else PARTIALLY_RESOLVED / NOT_RESOLVED
        API->>DB: status IN_PROGRESS / REOPENED
    else INSUFFICIENT_EVIDENCE
        API->>DB: remains VERIFICATION_PENDING for new evidence
    end
```

The submitting officer cannot verify their own evidence. AI cannot set a terminal outcome and cannot certify physical
accessibility. Administrative closure and accessibility verification remain separate concepts.

## 9. Database entity relationships

```mermaid
erDiagram
    USERS ||--o{ USER_ROLES : has
    ROLES ||--o{ USER_ROLES : grants
    USERS ||--o{ SESSIONS : owns
    USERS ||--o{ REPORTS : submits
    REPORTS ||--o{ REPORT_MEDIA : contains
    REPORTS ||--o{ AI_ANALYSIS_RUNS : analysed_by
    REPORTS ||--o{ ISSUE_REPORT_LINKS : becomes_or_evidences
    ISSUES ||--o{ ISSUE_REPORT_LINKS : consolidates
    ISSUES ||--o{ ISSUE_CONFIRMATIONS : confirmed_by
    ISSUES ||--o{ ISSUE_ASSIGNMENTS : assigned_to
    ISSUES ||--o{ ISSUE_STATUS_HISTORY : transitions
    ISSUES ||--o{ ISSUE_COMMENTS : has
    ISSUES ||--o{ VERIFICATION_EVENTS : verified_by
    ISSUES ||--o{ ISSUE_EDGE_LINKS : affects
    ISSUES ||--o{ REPAIR_CANDIDATES : has
    ISSUES ||--o{ EXTERNAL_SUBMISSIONS : tracked_in
    CITIES ||--o{ WARDS : contains
    CITIES ||--o{ JURISDICTIONS : contains
    CITIES ||--o{ DEPARTMENTS : operates
    DEPARTMENTS ||--o{ DEPARTMENT_ISSUE_RULES : routed_by
    DEPARTMENTS ||--o{ OFFICERS : staffed_by
    OFFICERS ||--o{ ISSUE_ASSIGNMENTS : receives
    CITIES ||--o{ GRAPH_NODES : maps
    GRAPH_NODES ||--o{ GRAPH_EDGES : connects_from
    GRAPH_EDGES ||--o{ ISSUE_EDGE_LINKS : impacted_by
    CITIES ||--o{ ESSENTIAL_DESTINATIONS : contains
    GRAPH_NODES ||--o{ ESSENTIAL_DESTINATIONS : anchors
    KNOWLEDGE_DOCUMENTS ||--o{ KNOWLEDGE_CHUNKS : chunked_into
    REPAIR_CANDIDATES ||--o{ REPAIR_PLAN_ITEMS : selected_in
    REPAIR_PLANS ||--o{ REPAIR_PLAN_ITEMS : contains
    USERS ||--o{ NOTIFICATIONS : receives
    USERS ||--o{ AUDIT_LOGS : acts
```

## 10. Module boundaries

| Module | Responsibility | Must not do |
|---|---|---|
| `core` | settings, security, sessions, CSRF, rate limits, errors, lifecycle | contain civic business rules |
| `models` | SQLAlchemy schema and enums | perform network I/O |
| `repositories` | focused persistence queries (issue-edge matching) | call Gemini |
| `services` | auth, reports, issues, media, geo, dedup, knowledge, outbox, notifications, government, analytics | silently fabricate data |
| `ai` | Gemini gateway, strict schemas, deterministic test/demo fixtures | make lifecycle decisions |
| `routing` | graph loading, profiles, explainable route search, impact modelling | modify operational graph |
| `optimization` | isolated simulation, benefit evaluation, budget optimisation | invent costs/populations |
| `verification` | evidence lifecycle, AI comparison orchestration, human decision | auto-certify resolution |
| `workers` | Celery app/tasks and inline dispatch mode | contain business logic |
| `api` | request validation, auth dependencies, response serialisation | bypass role/jurisdiction checks |

## 11. Deployment architecture

```mermaid
flowchart TB
    Internet -->|8080| NG[Nginx frontend]
    NG -->|/api| API[FastAPI backend]
    API --> DB[(PostgreSQL/PostGIS/pgvector)]
    API --> Redis[(Redis)]
    API --> MinIO[(MinIO)]
    WORKER[Celery worker] --> DB
    WORKER --> Redis
    WORKER --> MinIO
    BEAT[Celery beat] --> Redis
    WORKER --> Gemini[Gemini API]
    API --> Gemini
```

Docker Compose services: `db`, `redis`, `minio`, `backend`, `worker`, `beat`, `frontend`. The backend entrypoint runs
`alembic upgrade head` before starting Uvicorn. Readiness checks DB (including PostGIS/vector extensions), Redis, object
storage and AI configuration. Production requires a strong secret, secure cookies, MinIO and either real AI or an
explicitly disabled AI mode; test/demo modes and memory storage are rejected.

The optional GCP path keeps this Compose topology on one Compute Engine VM. Cloud Build builds/pushes the images and
deploys over IAP; Caddy terminates TLS and proxies the main host plus a separate media host to MinIO. The VM's attached
data disk stores the Docker volumes and a daily snapshot policy covers the whole data disk. This is a single-VM pilot
topology, not a highly available deployment; Postgres, Redis, MinIO, Caddy and the VM remain single points of failure.

## 12. Documented limitations and technical decisions

- Gov integration is intentionally not faked. Only the internal portal and PDF export are functional; an external
  adapter requires `GOVERNMENT_EXTERNAL_ADAPTER_ENABLED`, URL, token and a documented contract.
- OSM pedestrian attributes are inherently incomplete. The importer records only sourced tags and leaves unknowns
  unknown; a synthetic dataset is included so automated tests do not depend on Overpass availability.
- Routing uses the pilot graph loaded into NetworkX per request. This is intentionally simple and measured; a larger
  deployment would cache graphs and use contraction hierarchies or a routing service.
- Duplicate merging is human-controlled. The platform suggests candidates, preserves individual reports and prevents
  ambiguous automatic consolidation.
- The exact repair optimiser is exhaustive only for a small candidate set; larger plans use bounded greedy selection and
  clearly report approximate status.
- Automated redaction is not claimed. Administrators may upload a manually redacted replacement before publication.
