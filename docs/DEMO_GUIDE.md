# Demo Guide

## Preconditions

- Stack running (`./scripts/dev.sh` or local backend/frontend).
- For synthetic demo data: `SEED_DEMO_DATA=true` and `DEMO_PASSWORD` set in the deployment environment. Demo accounts are
  fictional and marked DEMO; the seed intentionally refuses to run without an explicit password and refuses in
  production.
- For route demos: load the synthetic graph with `python scripts/load_demo_graph.py` or use the graph created by the seed.
- To demonstrate the AI pipeline without a Gemini key, set `AI_MODE=test` in a non-production environment. Drafts and
  analysis runs will say `mode: test`; this is a deterministic fixture, not real inference. Never label it as real.

## Accounts created by the seed

| Role | Default email | Password |
|---|---|---|
| Citizen | `citizen@demo.example.com` | `DEMO_PASSWORD` |
| Municipal officer | `officer@demo.example.com` | `DEMO_PASSWORD` |
| Municipal admin | `admin@demo.example.com` | `DEMO_PASSWORD` |
| Platform admin | `platform@demo.example.com` | `DEMO_PASSWORD` |

All seeded users have `is_demo=true`, and all seeded issues/reports/graph records are synthetic. No real official is
represented.

## Suggested walkthrough

1. **Public map** (`/map`): show moderated demo issues, filters, destination markers, optional pedestrian network. Point
   out DEMO labels and unknown/unverified conditions.
2. **Issue detail**: open the blocked-crossing demo issue; show public status history, confirmation count, approved media
   policy and mobility-impact calculation.
3. **Submit a report** (`/report`, citizen):
   - description with `[TEST:pothole]` or multilingual text; select a location inside the demo city boundary;
   - upload a small image; submit;
   - show the structured AI draft labelled test mode, correct the title/severity, confirm;
   - if a nearby public issue exists, demonstrate choosing it as duplicate evidence instead of creating a new issue.
4. **Moderation** (`/authority` as admin): open the pending issue, approve publication; show the public map update and
   public media moderation.
5. **Assignment** as admin: assign to the demo officer (Pedestrian department), show internal-only notice and SLA target.
6. **Officer workflow** as officer: accept assignment, start work, upload completion evidence. Show `VERIFICATION_PENDING`
   and that AI does not auto-resolve.
7. **Human verification** as admin: inspect AI advisory output; choose `VERIFIED_RESOLVED`, `PARTIALLY_RESOLVED`,
   `NOT_RESOLVED` or `INSUFFICIENT_EVIDENCE`. Show the resulting status and notification.
8. **Accessible route** (`/routes`, wheelchair): origin near the demo residence, destination demo hospital. Show baseline
   vs recommended route, avoided barriers, unknown segments and disclaimer. Try a destination that is disconnected to show
   a clear no-route response.
9. **Repair planning** (`/authority/optimization` as admin): create candidates with user-provided costs, run a
   simulation, then create a budget plan. Show baselines, solver status, remaining budget and the simulated label.
10. **Civic knowledge** (`/knowledge`): search the synthetic demo source; show citations and insufficient-evidence
    behaviour instead of an invented answer.
11. **Analytics** (`/analytics` as admin): toggle demo inclusion; show actual vs simulated separation, verified resolution
    rate, hotspots and budget utilisation.

## What not to say during a demo

- Do not claim the synthetic records are real Pune/PCMC complaints or officials.
- Do not claim a generated complaint was sent to a real government department.
- Do not claim AI certified accessibility or guaranteed a safe route.
- Do not show `/reports` raw media as public evidence unless it has been approved.
- Do not present test/demo AI output as real Gemini inference.
- Do not quote fabricated repair costs or affected population numbers.
