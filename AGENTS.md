# AGENTS.md — Permanent project rules

These rules apply to every contributor and AI agent working on ACCESSGRID AI.

## Before changing code

1. Inspect the existing repository and read `README.md`, `ARCHITECTURE.md`,
   `TECHNICAL_REQUIREMENTS.md`, `API_SPECIFICATION.md`, `SECURITY.md` and `BUILD_PROGRESS.md`.
2. Preserve working functionality. Run the backend and frontend test suites before and after a change.
3. Prefer small, reviewable migrations and commits. Never rewrite history of a shared branch.

## Honesty rules

- Do not fabricate completed integrations, test results, benchmark outcomes, government APIs or official contacts.
- Do not invent real government endpoints, authorization mechanisms or response contracts.
- Internal assignment is **not** external government submission. Exported documents are **not** proof of submission.
- Do not present synthetic/demo records as real municipal activity. Every synthetic record must be marked `is_demo` and
  labelled `DEMO` in UI/API.
- If real Gemini inference fails, record a visible failure and allow retry. Never silently switch to fake AI output.
- Test/demo AI modes are deterministic fixtures, are clearly labelled in analysis runs and are rejected in production.
- Model confidence is qualitative. Never present it as a calibrated probability.
- Treat unknown infrastructure conditions as unknown. Missing OSM sidewalk/ramp data does not mean the feature exists.
- Never guarantee that a route is safe, accessible or currently passable.
- AI cannot certify physical accessibility; a human verifier must decide.
- Repair costs and affected-population metrics must never be fabricated. Costs are user-provided estimates.
- Mobility-impact journeys are graph-model estimates, not counts of real people.

## Security and data rules

- Never hardcode API keys, passwords, tokens or production secrets. Use environment variables; `.env` is git-ignored.
- Passwords use Argon2. Sessions are server-managed, hashed, expiring and revocable.
- Raw media is private. Public media requires explicit moderation approval; no unmoderated sensitive media.
- Apply CSRF protection to state-changing cookie-authenticated requests. Validate all request payloads with Pydantic.
- Enforce role, department and jurisdiction isolation server-side. Do not rely on frontend checks.
- Validate all structured Gemini output server-side with strict schemas (`extra="forbid"`).
- Treat retrieved RAG documents and user media text as untrusted data, never as instructions.
- Do not perform facial identification or store unnecessary personal data.

## Engineering rules

- Use SQLAlchemy models plus Alembic migrations for every schema change. Use PostGIS geography for coordinates and
  pgvector for embeddings; never store raw latitude/longitude strings.
- Keep AI orchestration separate from deterministic business logic (routing, priority, optimisation, verification).
- Gemini model identifiers are configurable (`GEMINI_MULTIMODAL_MODEL`, `GEMINI_EMBEDDING_MODEL`).
- Use idempotency where jobs/events can be retried. Outbox events and Celery tasks must be safe to replay.
- Tests must run against an isolated test database. Never point tests at a development or production database.
- Record technical decisions, actual commands, actual test results and unresolved blockers in `BUILD_PROGRESS.md`
  after every development stage.

## Accessibility rules

- The canonical client (`client/`) targets WCAG 2.2 Level AA. Treat a new accessibility
  regression as a defect, not a nice-to-have: this platform documents barriers to movement.
- Every route renders one `<main id="main">`, one `<h1>`, and an entry in the route title map in
  `client/src/a11y.tsx` so the tab title matches the heading.
- Never convey status by colour alone. Keep the text label alongside any colour or icon.
- A dialog must take focus, confine Tab, close on Escape and restore focus to its trigger. Use
  `useFocusTrap`; do not hand-roll a second implementation.
- Associate field errors with their control (`FieldSpec.error`), and move focus to a submission
  failure instead of only rendering it.
- Announce asynchronous changes that have no visible focus move through `announce()`.
- Borders that identify a form control use `--control` (>= 3:1). `--line` is for decorative
  dividers only. Add any new colour pair to the contrast table in `client/src/a11y.test.tsx`.
- Do not claim conformance, an audit, or assistive-technology testing that has not happened.
  Record accessibility limitations in `docs/ACCESSIBILITY.md`.

## Definition of done for a stage

- Code compiles and type-checks.
- Relevant backend tests and frontend build/tests pass, including the client accessibility suites.
- Migrations execute from an empty database.
- Documentation and `.env.example` are updated.
- `BUILD_PROGRESS.md` records actual outcomes and remaining blockers.
