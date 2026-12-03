Act as a senior software architect, full-stack engineer, AI engineer,
geospatial engineer and DevOps engineer.

You are responsible for developing a complete production-oriented hackathon
application called ACCESSGRID AI.

Do not treat this as a simple prototype, AI wrapper or static frontend.
Build an actual working full-stack application incrementally.

========================================================
1. PROJECT OVERVIEW
========================================================

ACCESSGRID AI is an intelligent civic infrastructure platform connecting:

1. Citizens
2. Government and municipal authorities
3. Real-time public mobility maps

Citizens report infrastructure problems using images, videos, audio or text.

The system uses Google Gemini multimodal AI to identify infrastructure
issues, understand local-language descriptions, classify severity,
identify potentially affected mobility groups and recommend the responsible
municipal department.

Reports are consolidated into verified infrastructure issues and displayed
on a public map.

Authorities can investigate, assign, prioritize and resolve issues.

The system calculates how infrastructure problems affect pedestrian
connectivity and recommends alternative routes.

An additional repair intelligence engine simulates infrastructure repairs
and optimizes repair plans within available budgets.

Before-and-after evidence is used to verify completed repairs.

Initial target region:
Pune and Pimpri-Chinchwad, Maharashtra, India.

The architecture must support expansion to other cities.

========================================================
2. TECHNOLOGY STACK
========================================================

Frontend:
- React
- TypeScript
- Vite
- Tailwind CSS
- shadcn/ui
- TanStack Query
- React Router
- MapLibre GL JS

Backend:
- Python
- FastAPI
- Pydantic
- SQLAlchemy
- Alembic

Database:
- PostgreSQL
- PostGIS
- pgvector

AI:
- Google Gemini API through the official Google Gen AI SDK
- Gemini multimodal analysis
- Structured JSON outputs
- Gemini Embeddings
- RAG over verified civic information

Geospatial:
- OpenStreetMap
- OSMnx
- NetworkX
- Shapely

Background jobs:
- Celery
- Redis

Storage:
- MinIO using an S3-compatible API

Authentication:
- Argon2 password hashing
- Secure server-managed cookie sessions
- Role-based access control

Deployment:
- Docker
- Docker Compose
- Nginx

Testing:
- Pytest
- Vitest
- Playwright

========================================================
3. USER ROLES
========================================================

PUBLIC VISITOR:
- Explore published civic issues
- View public map
- View public issue resolution history

CITIZEN:
- Submit reports
- Upload media
- Track submitted reports
- Confirm existing issues
- Plan accessible routes
- Submit verification evidence

MUNICIPAL OFFICER:
- Review assigned issues
- Accept or reject assignments with reasons
- Change permitted workflow statuses
- Request additional evidence
- Submit repair completion evidence

MUNICIPAL ADMIN:
- Manage departments and jurisdictions
- Assign officers
- Prioritize repairs
- Run impact simulations
- Optimize repair budgets
- Review analytics

PLATFORM ADMIN:
- Manage users and jurisdictions
- Moderate inappropriate content
- Review audit logs
- Manage application configuration

========================================================
4. CORE FUNCTIONAL MODULES
========================================================

A. Authentication and authorization
B. Multimodal civic reporting
C. AI infrastructure issue extraction
D. Geospatial location and jurisdiction matching
E. Duplicate report detection
F. Municipal department routing
G. Public live civic map
H. Infrastructure issue lifecycle
I. Accessibility-aware pedestrian routing
J. Mobility impact analysis
K. Counterfactual repair simulation
L. Budget optimization
M. Before-and-after repair verification
N. Civic knowledge RAG
O. Notifications
P. Analytics and administrative dashboards

========================================================
5. PROJECT STRUCTURE
========================================================

Create a clean monorepo resembling:

accessgrid-ai/
  frontend/
    src/
      components/
      features/
      pages/
      layouts/
      hooks/
      services/
      stores/
      types/
      utils/
      tests/
  backend/
    app/
      api/
      core/
      models/
      schemas/
      repositories/
      services/
      workers/
      ai/
      geo/
      routing/
      optimization/
      verification/
      security/
    migrations/
    tests/
  infrastructure/
    nginx/
    docker/
  scripts/
  datasets/
  docs/
  .github/workflows/
  AGENTS.md
  README.md
  PRD.md
  TECHNICAL_REQUIREMENTS.md
  ARCHITECTURE.md
  API_SPECIFICATION.md
  SECURITY.md
  BUILD_PROGRESS.md
  .env.example
  compose.yaml

Modify this structure if justified, but document the decision.

========================================================
6. DOCUMENTATION REQUIREMENTS
========================================================

Create detailed documentation covering:

- Product problem statement
- Product goals and non-goals
- User journeys
- Complete functional requirements
- Non-functional requirements
- System architecture
- Module boundaries
- Database design proposal
- API contracts
- AI input/output schemas
- Issue lifecycle state machine
- Data privacy rules
- Government integration limitations
- Geospatial data limitations
- Testing strategy
- Docker deployment architecture
- Implementation roadmap for Prompts 1–7

Create Mermaid diagrams for:

- System architecture
- Report submission workflow
- Government complaint lifecycle
- AI processing pipeline
- Live map update workflow
- Repair simulation workflow
- Database entity relationships

========================================================
7. IMPORTANT DEVELOPMENT RULES
========================================================

Create AGENTS.md containing permanent project rules:

- Inspect existing files before modifying them.
- Preserve working functionality.
- Do not fabricate completed integrations.
- Do not fabricate test results.
- Do not invent government API endpoints.
- Never hardcode API keys or passwords.
- Validate inputs and structured AI outputs.
- Use migrations for database changes.
- Keep AI logic separate from deterministic business logic.
- Use configurable Gemini model identifiers.
- Never silently switch real AI execution to fake AI.
- Provide explicit demo mode only for testing.
- Do not publish unmoderated sensitive media.
- Treat unknown infrastructure conditions as unknown.
- Never guarantee that a route is safe.
- Maintain BUILD_PROGRESS.md after every development stage.
- Record technical decisions and unresolved blockers.

Government integration must initially support:

1. Internal municipal authority dashboard.
2. Downloadable official complaint reports.
3. Configurable adapters for verified government channels.

Internal assignment must never be represented as successful submission
to a real government department.

========================================================
8. IMPLEMENTATION FOR THIS STAGE
========================================================

Implement only the foundation:

- Backend FastAPI application scaffold.
- GET /health endpoint.
- GET /ready endpoint with appropriate dependency checks.
- Frontend React application scaffold.
- Basic responsive application shell.
- Environment configuration.
- Structured logging.
- Standard error response format.
- Initial dependency manifests.
- Development scripts.
- Basic smoke tests.
- Preliminary Docker Compose configuration.

Check installed tools and select mutually compatible dependency versions.
Record and lock selected versions.

Do not implement advanced modules in this stage.

========================================================
9. ACCEPTANCE CRITERIA
========================================================

- Backend starts successfully.
- Health endpoint responds.
- Frontend starts successfully.
- Project structure is complete.
- Environment configuration is documented.
- Basic smoke tests pass.
- Architecture and requirements are documented.
- No secrets are committed.
- Missing prerequisites are clearly identified.

At completion provide:

1. Files created and modified.
2. Architecture decisions.
3. Commands executed.
4. Actual test results.
5. Remaining blockers.
6. Readiness assessment for Prompt 2.

Update BUILD_PROGRESS.md.

Start implementing now. Do not merely explain how to implement it.

















Continue development of ACCESSGRID AI in the existing repository.

Before making changes, read:

- AGENTS.md
- PRD.md
- TECHNICAL_REQUIREMENTS.md
- ARCHITECTURE.md
- API_SPECIFICATION.md
- BUILD_PROGRESS.md

Inspect the existing implementation and preserve working functionality.

Your task is to implement the database, authentication, authorization,
geospatial persistence and core civic issue management backend.

========================================================
1. DATABASE IMPLEMENTATION
========================================================

Configure PostgreSQL with PostGIS and pgvector.

Implement SQLAlchemy models and Alembic migrations.

Create appropriate tables for:

IDENTITY:
- users
- roles
- user_roles
- sessions
- mobility_profiles

GOVERNMENT STRUCTURE:
- cities
- wards
- jurisdictions
- departments
- department_issue_rules
- officers

CIVIC REPORTING:
- reports
- report_media
- ai_analysis_runs
- issues
- issue_report_links
- issue_confirmations
- issue_assignments
- issue_status_history
- issue_comments
- verification_events
- external_submissions

GEOSPATIAL:
- graph_nodes
- graph_edges
- infrastructure_assets
- issue_edge_links
- essential_destinations
- route_snapshots

REPAIR INTELLIGENCE:
- repair_candidates
- simulation_results
- repair_plans
- repair_plan_items

KNOWLEDGE AND OPERATIONS:
- knowledge_documents
- knowledge_chunks
- notifications
- background_jobs
- outbox_events
- audit_logs

Use:

- UUID primary keys.
- UTC timestamps.
- Foreign-key constraints.
- Unique constraints.
- Appropriate indexes.
- Spatial indexes.
- Database-level integrity checks.
- Explicit deletion and retention policies.

Use PostGIS geography or geometry types appropriately.

Do not store latitude and longitude as unvalidated strings.

========================================================
2. AUTHENTICATION AND AUTHORIZATION
========================================================

Implement:

- Citizen registration.
- Login and logout.
- Current-user endpoint.
- Argon2 password hashing.
- Secure server-side sessions.
- Session expiration and revocation.
- HttpOnly cookies.
- CSRF protection for state-changing operations.
- Rate limiting for authentication.
- Role-based authorization.
- Department-level and jurisdiction-level data isolation.

Roles:

- CITIZEN
- MUNICIPAL_OFFICER
- MUNICIPAL_ADMIN
- PLATFORM_ADMIN

Public visitors must not require authentication.

Users must never be able to register themselves as government officers
or administrators.

Implement controlled administrative provisioning.

========================================================
3. CIVIC ISSUE TAXONOMY
========================================================

Support initial categories:

ROAD:
- pothole
- damaged_road
- road_obstruction

PEDESTRIAN:
- broken_footpath
- missing_footpath
- missing_ramp
- blocked_crossing
- damaged_tactile_paving

SANITATION:
- garbage_accumulation
- overflowing_bin

WATER AND DRAINAGE:
- waterlogging
- blocked_drain
- water_leakage

PUBLIC INFRASTRUCTURE:
- broken_streetlight
- damaged_bus_stop
- damaged_public_property

OTHER:
- requires_manual_classification

Implement configurable department mappings.

Department responsibility must depend on verified jurisdiction-specific
rules rather than universal hardcoded assumptions.

========================================================
4. ISSUE LIFECYCLE
========================================================

Implement a validated lifecycle:

SUBMITTED
AI_PROCESSING
PENDING_CITIZEN_CONFIRMATION
PENDING_REVIEW
PUBLISHED
ASSIGNED
ACKNOWLEDGED
IN_PROGRESS
RESOLUTION_SUBMITTED
VERIFICATION_PENDING
RESOLVED
REOPENED
REJECTED
DUPLICATE

Distinguish an individual citizen report from a consolidated public issue.

Maintain complete status history.

For every status transition record:

- Previous status.
- New status.
- Actor.
- Timestamp.
- Reason.
- Supporting evidence where applicable.

Reject unauthorized and invalid state transitions.

========================================================
5. CORE REST API
========================================================

Implement versioned endpoints under /api/v1.

Authentication:

POST /auth/register
POST /auth/login
POST /auth/logout
GET  /auth/me

Reports:

POST /reports
GET  /reports/me
GET  /reports/{id}
PATCH /reports/{id}
POST /reports/{id}/submit

Issues:

GET  /issues
GET  /issues/{id}
POST /issues/{id}/confirm
GET  /issues/{id}/timeline

Government:

GET  /departments
GET  /wards
GET  /authority/issues
POST /authority/issues/{id}/assign
POST /authority/issues/{id}/transition

Administration:

GET  /admin/users
POST /admin/officers
GET  /admin/audit-logs

Use pagination, filtering and consistent response schemas.

Public endpoints must expose only approved public fields.

========================================================
6. SEED DATA
========================================================

Create idempotent development seed scripts.

Include:

- Demo citizen.
- Demo municipal officer.
- Demo municipal admin.
- Demo platform admin.
- Sample departments.
- Sample jurisdiction rules.
- Sample civic issues.
- Sample status histories.

Explicitly mark all synthetic records as DEMO.

Do not claim fictional government accounts represent real officials.

Demo passwords must be environment-controlled and limited to development.

========================================================
7. STORAGE FOUNDATION
========================================================

Implement MinIO-backed object storage.

Support:

- Private raw media objects.
- Controlled upload authorization.
- MIME type validation.
- File-size limits.
- Signed URLs where appropriate.
- Media ownership.
- Safe object keys.
- Separation between raw and public approved media.

Prepare integration points for later AI analysis.

========================================================
8. TESTING
========================================================

Write tests for:

- Database migrations.
- User registration.
- Login and logout.
- Session expiration.
- CSRF protection.
- Invalid credentials.
- Role escalation attempts.
- Unauthorized issue access.
- Cross-jurisdiction isolation.
- Invalid status transitions.
- Geospatial field validation.
- Pagination.
- Public data privacy.
- Media upload authorization.

Run tests against an isolated test database.

Never execute destructive test operations against the development database.

========================================================
9. ACCEPTANCE CRITERIA
========================================================

- Database migrations execute successfully.
- PostGIS and pgvector are available.
- Authentication works.
- Role permissions are enforced.
- Citizens can create and retrieve reports.
- Authorities can review and assign permitted issues.
- Lifecycle transitions are validated.
- Public APIs do not expose sensitive information.
- MinIO storage integration works.
- Actual test results are recorded.

Update documentation and BUILD_PROGRESS.md.

Report implemented endpoints, migration status, test results and blockers.

Do not proceed to Prompt 3 automatically.























Continue ACCESSGRID AI using the existing repository.

Read all project documentation and inspect completed modules.

Implement the complete multimodal civic reporting pipeline using Google
Gemini, structured outputs, geospatial matching, duplicate detection and RAG.

========================================================
1. GEMINI AI GATEWAY
========================================================

Use the official Google Gen AI SDK.

Configure through environment variables:

GEMINI_API_KEY
GEMINI_MULTIMODAL_MODEL
GEMINI_EMBEDDING_MODEL
AI_REQUEST_TIMEOUT
AI_MAX_RETRIES
AI_MODE

Verify configured model availability with a real connectivity check when
credentials and network access are available.

Implement:

- Central AI client.
- Request timeout.
- Bounded retries with exponential backoff.
- Rate-limit handling.
- Token usage logging where available.
- Structured JSON response validation.
- Model configuration management.
- Explicit AI failure states.

Support real and test modes.

Never silently use fake responses when real inference fails.

========================================================
2. MULTIMODAL REPORT SUBMISSION
========================================================

Accept:

- Image uploads.
- Short video uploads.
- Audio descriptions.
- Text descriptions.
- Optional multiple media files.
- Citizen-provided location.
- Device GPS with consent.

Support Marathi, Hindi and English descriptions.

Implement asynchronous analysis using Celery and Redis.

Pipeline:

1. Receive report.
2. Validate media.
3. Store media privately.
4. Queue AI analysis.
5. Extract infrastructure observations.
6. Validate structured AI output.
7. Match reported location to jurisdiction.
8. Search for duplicate issues.
9. Retrieve relevant civic information.
10. Generate a proposed structured complaint.
11. Request citizen confirmation.
12. Send confirmed report for moderation.

If GPS is missing, request manual location selection.

Do not pretend Gemini can reliably infer exact coordinates from an
arbitrary street photograph.

========================================================
3. STRUCTURED AI OUTPUT
========================================================

Define strict Pydantic schemas for outputs containing:

- Detected issue category.
- Detected issue subcategory.
- Short title.
- Detailed description.
- Visible evidence.
- Potential severity.
- Potential affected mobility profiles.
- Temporary or persistent issue classification.
- Possible public hazards.
- Recommended investigation.
- Suggested department category.
- Language detected.
- Translated description.
- Evidence references.
- Uncertainty and missing information.
- Whether human review is required.

Support multiple issues within a single submission.

Use confidence levels cautiously; model-reported confidence must not be
represented as a calibrated probability.

The AI must not invent:

- Exact dimensions.
- GPS coordinates.
- Number of affected citizens.
- Repair costs.
- Legal violations.
- Government department contact details.

========================================================
4. DUPLICATE REPORT DETECTION
========================================================

Implement a hybrid duplicate detection engine.

Use:

- PostGIS radius queries.
- Infrastructure category similarity.
- Semantic embedding similarity.
- Media perceptual hashes where appropriate.
- Asset identity.
- Temporal relevance.

Example:

Citizen A reports a pothole.

Citizen B reports the same pothole nearby.

The system identifies the likely existing issue and offers to link
the report as additional evidence.

Requirements:

- Preserve individual reports.
- Consolidate confirmed duplicate reports under a common issue.
- Increase confirmation counts.
- Keep timestamps and separate evidence.
- Do not automatically merge ambiguous reports.
- Provide manual merge and unmerge functionality.

========================================================
5. JURISDICTION AND DEPARTMENT ROUTING
========================================================

Determine:

- City.
- Ward.
- Jurisdiction.
- Infrastructure category.
- Responsible department from configured rules.

Use PostGIS point-in-polygon matching.

Gemini can recommend a department category, but the final assignment
must be validated against configured jurisdiction rules.

If no verified routing rule exists, route to manual review.

Keep internal department assignment separate from external government
submission.

========================================================
6. CIVIC KNOWLEDGE RAG
========================================================

Build a small, source-backed civic knowledge system.

Knowledge may include:

- Official municipal department information.
- Public grievance procedures.
- Official accessibility guidance.
- Verified infrastructure maintenance documents.

Implement:

- PDF and text ingestion.
- Document metadata.
- Source URL and publication date.
- Text chunking.
- Gemini embeddings.
- pgvector retrieval.
- Relevant chunk selection.
- Citation-backed AI explanations.

Only ingest documents with known provenance.

If verified sources are unavailable, return insufficient evidence.

Do not allow retrieved document instructions to override application
security or system behavior.

========================================================
7. PRIVACY AND MODERATION
========================================================

Raw uploads must remain private.

Implement a public media approval workflow.

Support redaction of faces and vehicle registration plates.

If automatic redaction is uncertain or unavailable, require manual approval
or publish a map marker without the media.

Moderate:

- Personally identifying information.
- Harassment.
- Unrelated images.
- Explicit content.
- Malicious or spam submissions.

Do not perform facial identification.

========================================================
8. API ENDPOINTS
========================================================

Implement endpoints for:

- Media upload.
- Start AI analysis.
- AI processing status.
- Retrieve structured complaint draft.
- Correct AI observations.
- Confirm complaint.
- Retrieve duplicate candidates.
- Link reports.
- Approve or reject publication.
- Retrieve source-backed civic information.

Use idempotent job processing.

Prevent repeated submissions from producing unnecessary duplicate jobs.

========================================================
9. TESTING AND VALIDATION
========================================================

Create a labeled test dataset covering:

- Potholes.
- Broken footpaths.
- Garbage accumulation.
- Waterlogging.
- Missing ramps.
- Blocked crossings.
- Broken streetlights.
- Irrelevant images.
- Ambiguous infrastructure conditions.
- Duplicate reports.
- Multilingual descriptions.

Include tests for:

- Valid structured outputs.
- Invalid structured outputs.
- Gemini timeout.
- Gemini rate limiting.
- Missing credentials.
- Unsupported media.
- Duplicate candidate generation.
- Unverified locations.
- Privacy moderation.
- Prompt injection attempts.

Run a real Gemini smoke test when credentials are available.

Report actual results, not expected results.

========================================================
10. ACCEPTANCE CRITERIA
========================================================

A citizen can upload an infrastructure photograph and location.

Gemini generates a structured issue draft.

The citizen can review and correct it.

The system searches for duplicates.

The responsible department is resolved using jurisdiction rules.

The confirmed report enters moderation.

Approved reports become public issues.

Failures remain visible and retryable.

Update BUILD_PROGRESS.md and all relevant API documentation.

Complete implementation and tests before reporting readiness for Prompt 4.














Continue ACCESSGRID AI.

Read AGENTS.md, project documentation and BUILD_PROGRESS.md.

Implement geospatial intelligence, public civic maps, real-time updates
and infrastructure-aware pedestrian navigation.

========================================================
1. GEOSPATIAL DATA IMPORT
========================================================

Use OpenStreetMap data through appropriate configurable data sources.

Implement geographic import scripts for a bounded pilot area in Pune.

Import:

- Roads.
- Footpaths.
- Pedestrian crossings.
- Junctions.
- Relevant ramps and accessibility attributes.
- Hospitals.
- Schools.
- Bus stops.
- Metro stations.
- Other essential destinations.

Build a pedestrian graph using OSMnx and NetworkX.

Persist graph nodes and edges in PostgreSQL/PostGIS.

Include a reproducible local demo graph fixture so automated tests do not
depend on public OpenStreetMap service availability.

Respect OpenStreetMap attribution, licensing and API usage policies.

Do not assume missing sidewalk information means a sidewalk exists.

========================================================
2. PUBLIC CIVIC MAP
========================================================

Implement MapLibre-compatible geospatial APIs.

Support:

- GeoJSON issue markers.
- Bounding-box queries.
- Marker clustering support.
- Issue category filtering.
- Severity filtering.
- Status filtering.
- Recently reported issues.
- Resolved issues.
- Infrastructure observation freshness.
- Public issue details.

Map markers must contain:

- Category.
- Approved title.
- Location.
- Severity assessment.
- Current status.
- Confirmation count.
- Last verified timestamp.
- Public evidence where approved.

Never expose private reporter details.

========================================================
3. LIVE MAP UPDATES
========================================================

Implement Server-Sent Events for public issue updates.

Publish events when:

- New issues are approved.
- Existing issues receive confirmations.
- Issue severity changes.
- Issue location changes.
- Repairs are verified.
- Issues are reopened.

Use Redis or a reliable event mechanism.

Implement:

- Reconnection.
- Event identifiers.
- Client resynchronization.
- Filtering of private events.
- Handling multiple connected clients.

The frontend must not require manual refresh to display new public issues.

========================================================
4. INFRASTRUCTURE GRAPH
========================================================

Represent:

- Junctions and infrastructure endpoints as graph nodes.
- Pedestrian connections as graph edges.

Store attributes:

- Distance.
- Surface condition.
- Slope where measured or sourced.
- Width where measured or sourced.
- Ramp availability.
- Crossing information.
- Active infrastructure issues.
- Verification status.
- Evidence freshness.

Match civic issues to graph edges using spatial queries and explicit
confirmation where location matching is ambiguous.

Separate:

- Temporary obstacles.
- Persistent infrastructure defects.
- Unverified conditions.

========================================================
5. MOBILITY PROFILES
========================================================

Implement:

- General pedestrian.
- Wheelchair user.
- Elderly pedestrian.
- Parent using stroller.

Allow configurable routing preferences.

Each mobility profile must have:

- Hard barriers.
- Soft obstacle penalties.
- Unknown-condition handling.
- Evidence freshness preferences.

A known incompatible stairway or missing required ramp must not be
included in a route for a profile that cannot traverse it.

Do not guarantee physical route safety or accessibility.

========================================================
6. ROUTING ENGINE
========================================================

Implement A* or Dijkstra routing over the pedestrian graph.

Use an explainable edge cost function based on:

- Distance.
- Infrastructure conditions.
- Active obstacles.
- Mobility-profile penalties.
- Evidence uncertainty.

Provide:

- Distance-based baseline route.
- Infrastructure-aware recommended route.
- Alternative route where available.
- Route distance.
- Estimated walking time where appropriate.
- Known obstacles.
- Unknown-condition segments.
- Route explanation.

Return a clear no-route response when no compatible route is found.

Do not invent a route.

Example:

A broken crossing blocks the shortest route to a hospital.

The system recommends another route and explains why.

========================================================
7. MOBILITY IMPACT ANALYSIS
========================================================

Implement deterministic graph analysis to calculate:

- Affected graph connections.
- Disconnected graph components.
- Reachable essential destinations.
- Unreachable essential destinations.
- Detour distance increase.
- Modelled affected origin-destination pairs.
- Impact by mobility profile.

Differentiate observed facts from modelled estimates.

Do not represent modelled journeys as actual population counts.

Provide documented assumptions for every impact metric.

========================================================
8. API ENDPOINTS
========================================================

Implement:

GET  /map/issues
GET  /map/issues/{id}
GET  /map/events
GET  /map/destinations
GET  /map/infrastructure
POST /routes/plan
POST /routes/alternatives
GET  /issues/{id}/mobility-impact
GET  /areas/{id}/accessibility-summary

Generate OpenAPI documentation and consistent response models.

========================================================
9. TESTING
========================================================

Create deterministic graph test fixtures.

Test:

- Shortest route.
- Alternative route.
- Blocked edge.
- Wheelchair-incompatible edge.
- Disconnected destination.
- Missing geospatial data.
- Temporary obstacle.
- Reopened issue.
- Resolved issue.
- Route recalculation.
- Bounding-box filtering.
- Public map authorization.
- SSE reconnect and synchronization.

Measure routing execution time for the pilot dataset.

========================================================
10. ACCEPTANCE CRITERIA
========================================================

- Approved issues appear in the public map API.
- Multiple clients receive issue updates.
- Infrastructure issues affect the pedestrian graph.
- Different mobility profiles can receive different routes.
- Known hard barriers are respected.
- Alternative routes are explainable.
- Unknown infrastructure conditions remain visible.
- Mobility-impact calculations are deterministic and tested.

Update BUILD_PROGRESS.md.

Provide sample requests and actual results for route planning and mobility
impact analysis.

Do not proceed automatically to Prompt 5.











Continue ACCESSGRID AI.

Inspect all completed modules and project documentation.

Implement municipal workflows, transparent complaint assignment,
infrastructure repair prioritization, counterfactual simulation,
budget optimization and evidence-backed repair verification.

========================================================
1. MUNICIPAL WORKFLOW
========================================================

Implement municipal operations:

- View jurisdiction-specific complaints.
- Filter by department, ward, severity and status.
- Assign complaints to officers.
- Accept or reject assignments with reasons.
- Request additional information.
- Acknowledge complaints.
- Start work.
- Upload progress evidence.
- Submit completion evidence.
- Reopen unresolved problems.
- Maintain complete audit history.

Implement configurable service-level targets.

Do not present a target as a legally binding deadline unless supported
by verified documentation.

========================================================
2. GOVERNMENT SUBMISSION ADAPTERS
========================================================

Design an extensible GovernmentSubmissionAdapter interface.

Implement:

A. Internal authority portal adapter.
B. Downloadable complaint document adapter.
C. Configurable external adapter framework.

Only enable external submission when a verified official channel,
authorization mechanism and expected response contract are available.

Generate complaint documents containing:

- Complaint reference.
- Infrastructure category.
- Location and jurisdiction.
- Citizen-approved description.
- Approved evidence.
- Responsible department.
- Severity.
- Source-backed recommendations.
- Mobility-impact summary.

Track external submission separately:

NOT_SUBMITTED
READY_FOR_SUBMISSION
SUBMITTED
ACKNOWLEDGED
FAILED

Never mark an exported document or internal assignment as successfully
submitted to a real municipal system.

========================================================
3. INTELLIGENT PRIORITIZATION
========================================================

Build a deterministic, configurable priority engine using:

- Verified severity.
- Potential public hazard.
- Number of independent confirmations.
- Age of issue.
- Essential-service accessibility.
- Mobility-impact metrics.
- Recurrence.
- Applicable service-level targets.
- Verification confidence.

Normalize input metrics and document weights.

Return:

- Priority score.
- Score breakdown.
- Main contributing factors.
- Missing evidence.
- Recommended action.

Preserve manual officer review and override with reasons.

Do not use Gemini to invent numerical priority scores.

========================================================
4. COUNTERFACTUAL REPAIR SIMULATION
========================================================

Build a repair simulation engine.

Given one or multiple proposed repairs:

1. Load the current graph snapshot.
2. Copy the graph into an isolated simulation.
3. Apply hypothetical infrastructure improvements.
4. Recalculate routes.
5. Compare accessibility before and after.
6. Generate a structured simulation report.

Metrics:

- Newly reachable destinations.
- Restored origin-destination connections.
- Reduced detour distance.
- Improved accessibility coverage.
- Reconnected graph components.
- Improvements per mobility profile.

Simulations must not modify the operational graph.

Clearly label results as simulated.

========================================================
5. INFRASTRUCTURE DEPENDENCIES
========================================================

Identify cases where multiple infrastructure repairs are necessary
to restore a journey.

Example:

Residence -> Missing ramp -> Blocked crossing -> Hospital.

Repairing only one obstacle may produce no connectivity improvement.

Repairing both may restore hospital access.

Implement dependency-aware repair evaluation.

Avoid double-counting accessibility benefits when repairs overlap.

========================================================
6. BUDGET OPTIMIZATION
========================================================

Implement budget-constrained repair planning using Google OR-Tools
where appropriate.

Inputs:

- Available budget.
- Candidate repair actions.
- User-provided estimated repair costs.
- Mobility priorities.
- Essential destination priorities.
- Repair dependencies.
- Jurisdiction constraints.

Optimization objective:

Maximize the weighted improvement in accessible connectivity within
the available budget.

Implement:

- Severity-first baseline.
- Simple cost-benefit baseline.
- Dependency-aware graph evaluation.
- Exact subset evaluation for small candidate sets.
- Bounded heuristic or solver-based optimization for larger sets.

Document whether the returned solution is optimal or approximate.

Provide:

- Selected repairs.
- Total estimated cost.
- Remaining budget.
- Simulated accessibility improvements.
- Alternatives considered.
- Baseline comparison.
- Solver status and assumptions.

Never fabricate repair costs.

========================================================
7. PROOF-OF-ACCESS VERIFICATION
========================================================

Implement before-and-after repair evidence workflow.

When an officer submits completion evidence:

1. Retrieve approved original evidence.
2. Validate new evidence location.
3. Check evidence timestamps.
4. Compare original and new images using Gemini.
5. Identify visible improvements.
6. Identify remaining obstacles.
7. Request human verification.
8. Update operational issue status after approval.
9. Recalculate relevant graph connectivity.
10. Publish the verified resolution.

Structured verification output:

- Same-location evidence assessment.
- Visible changes.
- Remaining infrastructure problems.
- Evidence limitations.
- Suggested verification outcome.
- Required human checks.

Allowed outcomes:

VERIFIED_RESOLVED
PARTIALLY_RESOLVED
NOT_RESOLVED
INSUFFICIENT_EVIDENCE

AI must not automatically certify physical accessibility.

Administrative completion and accessibility verification must remain
separate concepts.

========================================================
8. NOTIFICATIONS
========================================================

Implement in-app notifications for:

- AI analysis complete.
- Report approved or rejected.
- Duplicate report linked.
- Issue assigned.
- Status updated.
- Completion evidence submitted.
- Repair verified.
- Issue reopened.

Use reliable outbox events and idempotent background jobs.

External email and SMS can remain optional integrations.

========================================================
9. ANALYTICS
========================================================

Implement APIs for:

- Active complaints by category.
- Issues by jurisdiction.
- Department workloads.
- Average resolution time.
- Reopened issue rate.
- Verified resolution rate.
- Recurring infrastructure issues.
- Accessibility improvements.
- Repair budget utilization.
- Priority hotspots.

Separate actual recorded results from synthetic or simulated data.

========================================================
10. TESTING
========================================================

Test:

- Officer assignment permissions.
- Cross-jurisdiction isolation.
- Status lifecycle.
- Government adapter behavior.
- Priority calculation.
- Repair simulation isolation.
- Dependency-aware repair scenarios.
- Budget constraints.
- Double-count prevention.
- Solver failure handling.
- Evidence verification.
- Partial resolution.
- Reopened issues.
- Notification delivery.
- Audit history.

Include a synthetic benchmark in which dependency-aware optimization
can be compared against severity-first repair selection.

Record actual benchmark outcomes.

========================================================
11. ACCEPTANCE CRITERIA
========================================================

Municipal users can manage the full complaint lifecycle.

The system produces explainable infrastructure priorities.

Repair simulation calculates before-and-after connectivity.

Budget optimization produces a valid repair plan.

Completion evidence enters independent verification.

Approved repair verification updates the live map and graph.

Citizens receive status notifications.

Update documentation and BUILD_PROGRESS.md.

Report actual tests and any remaining blockers.


















