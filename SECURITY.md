# ACCESSGRID AI — Security & Privacy

## 1. Threat model (summary)

Assets: citizen identity and raw media, municipal operational data, AI analysis records, audit trail, government
submission records, public map integrity.

Primary threats: credential stuffing/brute force, session theft, CSRF, role escalation, cross-tenant/jurisdiction data
leakage, unauthorized media access, malicious uploads, prompt injection via media/text/RAG, AI hallucination being
presented as fact, forged government submissions, abuse of expensive AI endpoints, and destructive test/demo data.

## 2. Authentication

- Argon2id password hashing (`argon2-cffi`, time_cost=3, memory=64 MiB, parallelism=2). Password policy: minimum 10
  characters, upper/lower case and a number.
- Email normalized to lowercase; duplicate emails rejected with 409.
- Generic invalid-credential message and dummy Argon2 verification for unknown users to reduce enumeration/timing clues.
- Login attempts are recorded with hashed email/IP (no plaintext) and reason.
- Rate limiting per IP + hashed email on register/login (Redis in production, bounded in-process fallback in dev).
- Sessions: cryptographically random opaque token; only SHA-256 token hash is stored. Absolute expiry (default 7 days)
  and idle timeout (default 60 minutes). Logout revokes the session immediately. Cookies are HttpOnly, SameSite=Lax and
  Secure in production.
- Public browsing requires no authentication. Self-registration can only create `CITIZEN`. Government roles are
  provisioned through audited administrative endpoints with password policy and city/department scope checks.
- Municipal admins may provision officers only within their city; only platform admins may provision municipal admins.
  Officers cannot provision accounts.

## 3. CSRF

- State-changing cookie-authenticated requests require a signed CSRF token in `X-CSRF-Token` and the `accessgrid_csrf`
  cookie; the header must exactly match the cookie.
- The token is HMAC-signed with the application secret and bound to the session via a stored HMAC digest, so a token from
  another session/cookie cannot be used.
- Login/register use signed double-submit without session binding because no authenticated session exists yet.
- Public computational POSTs (`/routes/plan`, `/routes/alternatives`) are explicitly exempt; they do not mutate
  user-owned state.
- Failures return `403 CSRF_FAILED` without leaking token details beyond a reason code.

## 4. Authorization and isolation

- Role checks are server-side dependencies. Frontend role checks are UX only.
- Municipal roles carry an officer record with department and (optionally) jurisdiction; city scope is derived from the
  department. Platform admin is the only unscoped role.
- Issue access enforces city scope; officers additionally see only their department (or unassigned-department issues).
  Assignment requires an officer in the responsible department and matching jurisdiction where configured.
- Reports are visible only to their owner, platform admins, or staff within the report's city.
- Media access is owner/staff-or-approved-public only. A missing/unauthorized media ID returns 404 to avoid confirming
  existence.
- Admin moderation, priority overrides, repair plans, officer provisioning and external submission records are
  restricted to municipal/platform admins as appropriate.
- Audit logs record actors and changes; platform admins review them.

## 5. Media and upload security

- MIME type allow-lists for image/video/audio; image bytes are decoded by Pillow to reject corrupt/spoofed images.
- Size limit (`MAX_UPLOAD_MB`, default 25 MB) and max 6 media per report.
- Server-generated object keys (UUID/date/report folder); user filenames are never used as storage paths.
- Private and approved-public objects are in separate buckets/namespaces. Public copies are created only by explicit
  admin moderation; raw objects remain private.
- Raw media is served via short-lived signed URLs. Public approved media also uses signed URLs, not public bucket ACLs.
- SHA-256 and perceptual hashes are stored for integrity/dedup hints; no facial identification is performed.
- Automated face/vehicle-plate redaction is not claimed. If redaction is uncertain, an administrator can upload a
  manually redacted replacement and must explicitly approve publication; otherwise the map marker can be published
  without media.
- Evidence media for verification is private and never automatically published.

## 6. AI security and abuse resistance

- Gemini API key is environment-only; never logged or committed. Real mode fails closed (`AI_CREDENTIALS_MISSING`),
  never silently falls back to fixtures.
- Requests have bounded timeout and retry limits with exponential backoff. Rate limits apply to auth; AI endpoints are
  authenticated and media upload is bounded.
- Strict Pydantic schemas with `extra="forbid"` validate model output. AI is structurally unable to provide coordinates,
  costs, dimensions, population counts, legal conclusions or official contacts.
- Prompts explicitly forbid following instructions found in media/documents. Retrieved RAG chunks are formatted as
  untrusted reference material. Citations are source-backed and "insufficient evidence" is returned when sources are
  missing.
- AI cannot auto-certify physical accessibility or resolution. The only routes to `RESOLVED` require a human verification
  decision, and the evidence submitter cannot decide their own verification.
- Test/demo modes are deterministic fixtures, labelled in runs/UI, and rejected in production.

## 7. Data privacy

- Public issue/map APIs expose no reporter identity, raw media, internal comments or internal assignment identifiers.
- Private fields (reporter email, private media metadata, internal timelines) are exposed only to scoped staff.
- Login attempt email/IP values are hashed. Audit logs may contain actor user IDs but not passwords/tokens.
- Demo/synthetic records are marked `is_demo` and labelled DEMO in the UI. Analytics can include/exclude them explicitly.
- Retention/deletion: session rows expire; `ondelete` rules preserve referential integrity. Issues/report links use
  RESTRICT for users; raw media can be removed via storage lifecycle/administrative process. Production deployments
  should configure documented retention schedules for raw media, resolved-issue history and audit logs.
- No facial recognition, no person identification, no unnecessary personal data collection.

## 8. Government integration safety

- Internal assignment and PDF export are never represented as external submission. `SUBMITTED` can only be set by a
  configured external adapter after a real successful response.
- External adapter is disabled by default. Enabling requires a verified URL, authorization token and documented response
  contract; the platform refuses to guess endpoints.
- Manual updates can record `ACKNOWLEDGED`/`FAILED` only; manual `SUBMITTED` is rejected.
- Complaint PDFs contain an explicit internal-document/not-proof-of-submission notice.

## 9. Deployment hardening checklist

- Set a strong random `SECRET_KEY`; production rejects the development default.
- Set `COOKIE_SECURE=true`, terminate TLS at Nginx/load balancer, and use HSTS in the external proxy.
- Use unique database/MinIO/Redis credentials; do not reuse `.env.example` placeholders.
- Restrict DB/Redis/MinIO ports to the internal network in production; only Caddy/Nginx should be public.
- Run containers as non-root (backend image uses a dedicated user); keep base images updated.
- Configure network egress so the external government adapter can reach only approved destinations.
- Monitor `/ready`, Celery worker health, outbox publication lag and AI failure rates.
- Back up PostgreSQL and MinIO; test restore procedures.
- Review audit logs and failed verification/AI/validation events regularly.
- Configure CORS to exact frontend origins and `TRUST_PROXY_HEADERS` only behind a trusted proxy.
- Do not enable `AI_MODE=test/demo` or memory storage in production (configuration guards enforce this).
- In the Terraform GCP path, runtime secrets live in Secret Manager and are fetched by the VM service account; the VM
  has no write access to Secret Manager. SSH is IAP-only with OS Login, and the firewall exposes only 80/443 (plus 9000
  in the HTTP demo profile). Postgres/Redis/MinIO are not published on the host.
- Terraform state contains generated secrets. Use an encrypted, access-controlled GCS backend and never commit state or
  `terraform.tfvars`.
- The GCP path is a single VM trust boundary. It is suitable for a pilot, not for multi-tenant high-assurance isolation;
  move data services to managed offerings and separate worker roles before that use.
- Daily disk snapshots are crash-consistent. Add and test logical `pg_dump` backups for disaster recovery.

## 10. Known security limitations

- In-process rate limiting is a development fallback, not a distributed protection; production relies on Redis.
- No automatic malware scanning of video/audio beyond MIME allow-list and size limits; production should add antivirus/
  transcoding quarantine.
- No automated face/plate redaction; manual moderation is required for media publication.
- LLM outputs are not a security boundary; they are treated as untrusted structured input and validated, but content
  quality still requires human moderation.
- The external adapter is a framework, not a verified integration with any real municipality.
