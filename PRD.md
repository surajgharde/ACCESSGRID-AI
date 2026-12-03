# ACCESSGRID AI — Product Requirements Document (PRD)

## 1. Problem

Citizens experience public infrastructure failures — blocked crossings, broken footpaths, missing ramps, potholes,
waterlogging, garbage, broken streetlights — but reporting is fragmented across phone calls, paper complaints,
social media and disconnected municipal inboxes. The evidence rarely becomes a durable, location-aware public record.
Municipal teams lack:

- one intake pipeline that understands images, audio, video and Marathi/Hindi/English text;
- jurisdiction-specific responsibility routing;
- a way to see how infrastructure failures affect **pedestrian accessibility**, especially for wheelchair users,
  elderly pedestrians and parents with strollers;
- explainable prioritisation and budget-aware repair planning;
- independent before-and-after verification.

## 2. Product goal

Build a production-oriented civic infrastructure intelligence platform that:

1. lets citizens report multimodal infrastructure problems and correct AI observations;
2. consolidates moderated reports into public, map-based civic issues;
3. models pedestrian connectivity and accessible routing with explicit uncertainty;
4. supports municipal assignment, resolution and independent verification;
5. simulates repairs and optimises repair selection under a user-supplied budget;
6. keeps a transparent, auditable trail without inventing government integrations.

## 3. Target region and expansion

Pilot region: Pune and Pimpri-Chinchwad, Maharashtra, India. The data model is city-scoped; boundaries, wards,
jurisdictions, departments and routing rules are configuration, not hardcoded assumptions. Other cities can be added by
creating boundaries, wards, jurisdictions, departments and verified routing rules.

## 4. Personas

### Public visitor
Explores published issues, the live map and public resolution history without authentication.

### Citizen
Registers, submits reports and media, reviews/corrects AI drafts, confirms issues once, tracks reports, plans accessible
routes and can submit evidence.

### Municipal officer
Sees issues in their department/jurisdiction, accepts or rejects assignments with reasons, starts work, uploads
progress and completion evidence, and sees a scoped workflow.

### Municipal admin
Manages city-scoped assignments and officers, moderates publication, prioritises repairs with deterministic scoring,
runs counterfactual simulations and budget optimisation, and reviews analytics.

### Platform admin
Manages users, provisions government roles, moderates content, manages civic knowledge sources and reviews audit logs.

## 5. Key user journeys

### Submit and publish a report
Citizen → add description/language/media/location → submit → AI structured draft → correct and confirm → moderation →
published issue on map → duplicate reports can be linked as evidence.

### Detect duplicate
Nearby existing issue → hybrid proximity/category/embedding/phash candidates → citizen chooses to link or create new.
Ambiguous candidates are never auto-merged. Admins can merge/unmerge reports manually.

### Accessible routing
Origin/destination → choose profile → hard barriers removed → explainable recommended route → distance baseline and
alternative shown → unknown conditions visible → no-route response when no compatible path exists.

### Repair verification
Officer uploads after evidence → AI comparison (advisory only) → human verifier decides → verified resolution updates
status/map/graph model → citizens receive notification.

### Repair planning
Candidates with user-provided costs → isolated graph simulation → dependency-aware benefits → budget-constrained
selection → baselines compared → plan stored with solver status and assumptions.

## 6. Functional scope (implemented)

- Authentication: register/login/logout/current user, Argon2, server sessions, CSRF, rate limits, RBAC.
- Multimodal report pipeline: private media, AI analysis runs, draft corrections, confirmation.
- AI: Gemini multimodal structured analysis, embeddings, source-backed RAG, explicit failure states.
- Duplicate detection: PostGIS radius, category, embeddings, perceptual hashes; human-controlled merges.
- Jurisdiction routing: point-in-polygon city/ward/jurisdiction + configurable department rules.
- Public map: GeoJSON issues, filters, bounding boxes, clustering, live SSE, destinations and infrastructure layers.
- Pedestrian graph: OSM import script, synthetic demo fixture, mobility profiles, A*/Dijkstra-compatible explanation.
- Mobility impact: deterministic reachability/detour/component modelling with assumptions.
- Municipal workflows: assignment accept/reject, status machine, SLA target tracking, comments, progress/completion
  evidence, human verification, reopening, audit history.
- Government adapters: internal portal and document export; external framework disabled unless verified configuration.
- Repair intelligence: deterministic priority scoring, counterfactual simulation, dependency-aware budget optimisation.
- Notifications: transactional outbox, in-app notifications, SSE public events.
- Analytics: categories, jurisdictions, departments, resolution time, reopened/verified rates, hotspots, budget use,
  accessibility improvements with actual/simulated separation.
- Frontend: civic map, issue browsing/detail, report wizard, citizen dashboard, authority workflow, optimisation,
  admin console, analytics, route planner, civic knowledge search.

## 7. Non-goals

- Automatically filing complaints into real government systems without a verified adapter and authorization.
- Facial recognition or identifying people in citizen media.
- Inferring exact coordinates from photographs.
- Guaranteeing route safety or accessibility.
- Legal conclusions, violation determination, or official repair-cost estimates.
- Replacing human moderation or field verification.
- Real-time traffic navigation.

## 8. Success criteria

- A citizen can complete report → AI draft → correction → confirmation → moderation → public issue.
- Authorities cannot see complaints outside their role/city/department scope.
- Every issue transition is validated and recorded with actor, reason and timestamp.
- Wheelchair/stroller routes exclude known stairs, missing ramps, narrow segments and blocked crossings.
- Unknown conditions remain visible in route output; no-route is explicit.
- Simulated repairs never modify the operational graph and are labelled simulated.
- Repair plans never fabricate costs and always compare against severity-first and cost-benefit baselines.
- AI comparison never auto-certifies resolution; a human decision is required.
- Public APIs never reveal reporter identity or private media.
- All actual test results are recorded.

## 9. Privacy and responsible AI

- Raw uploads private by default; approved public copies are separate objects.
- No facial identification. Automatic face/plate redaction is not claimed; a manual redacted replacement can be uploaded
  and explicitly approved.
- Prompt injection in media/descriptions/RAG cannot override system behaviour; structured output has no fields for
  invented coordinates, costs or legal conclusions.
- Gemini confidence is not calibrated; UI labels it as qualitative.
- Human review is required for ambiguous classifications and all physical verification decisions.

## 10. Roadmap

| Prompt | Scope | Status |
|---|---|---|
| 1 | Foundation, repository, health/readiness, frontend shell, environment, docs, Docker skeleton | Implemented |
| 2 | Database/PostGIS/pgvector, auth/RBAC/CSRF, civic taxonomy, issue lifecycle, core APIs, seed, MinIO, tests | Implemented |
| 3 | Gemini gateway, multimodal pipeline, strict structured drafts, duplicates, jurisdiction routing, RAG, moderation, tests | Implemented (real Gemini smoke environment-gated) |
| 4 | OSM import/fixtures, public map, SSE, pedestrian graph, mobility profiles, routing, impact, tests | Implemented (live OSM import environment-gated) |
| 5 | Municipal workflows, government adapters, priority, counterfactual simulation, budget optimisation, verification, notifications, analytics, benchmark | Implemented |
| 6 | Production hardening: observability/alerting, load and soak testing, backup/restore drills, large-graph routing cache, malware scanning/transcoding, automated moderation, dependency/security scanning | Planned |
| 7 | Verified government-channel integrations, multi-city operations, contract-backed SLA configuration, accessibility audit partnerships, independent model evaluation and calibration | Planned / requires external authorization |

## 11. Roadmap beyond Prompt 5

- Prompt 6: production hardening, observability, load testing, backup/restore, expanded automated moderation.
- Prompt 7: verified government-channel integrations, multi-city operations, contract-backed SLA configuration,
  accessibility audit partnerships and independent evaluation of model quality.
