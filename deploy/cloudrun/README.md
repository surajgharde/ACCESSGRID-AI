# Deploy to Cloud Run from GitHub (Dockerfile build)

One Cloud Run service, built straight from this repository's root
[`/Dockerfile`](../../Dockerfile) by a Cloud Build trigger that Cloud Run
creates when you connect the GitHub repo. Every push to `main` builds a new
image and rolls out a new revision.

```
git push origin main
        |
        v
Cloud Build trigger  --build /Dockerfile-->  Artifact Registry
        |                                    (cloud-run-source-deploy)
        v
Cloud Run service "accessgrid"
        nginx :$PORT
          |-- /            -> React SPA (client/, built into the image)
          |-- /api/v1/*    -> uvicorn 127.0.0.1:8000
          +-- /health /ready /docs -> uvicorn
                 |
                 v
        Cloud SQL for PostgreSQL 16 (PostGIS + pgvector + pg_trgm)
```

**Status:** the image builds and pushes on Cloud Build, and has been run
locally from the published build to confirm it opens `$PORT`, serves the SPA
and its deep links, proxies `/docs` and `/openapi.json`, answers `/health` 200
and reports `/ready` 503 when no database is attached. The service
configuration in steps 1-5 (Cloud SQL, secrets, variables, the Cloud SQL
connection) is what makes a revision fully functional. Replace this line with
the service URL and the date once your first revision is serving.

Everything is one container, so there is no CORS to configure, no second URL
and no reverse proxy to run yourself. The multi-container paths are untouched:
`compose.yaml`, `deploy/docker/` and `deploy/gcp/` still build
`backend/Dockerfile` and `client/Dockerfile` separately.

---

## 0. Prerequisites

- A GCP project with billing enabled, and `Owner` on it — or `Cloud Run Admin`
  + `Cloud Build Editor` + `Cloud SQL Admin` + `Secret Manager Admin` +
  `Service Account User`.
- This repository pushed to GitHub (`origin` is
  `github.com/surajgharde/ACCESSGRID-AI`).
- Admin rights on the GitHub repo, to install the Cloud Build GitHub App.

Enable the APIs once — **APIs & Services -> Enable APIs**, or:

```bash
gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  sqladmin.googleapis.com \
  secretmanager.googleapis.com
```

Pick one region and use it everywhere (`asia-south1` for a Pune demo,
`us-central1` otherwise). Cloud Run and Cloud SQL must share it.

---

## 1. Create the database (Cloud SQL for PostgreSQL)

**SQL -> Create instance -> PostgreSQL**

| Field | Value |
| --- | --- |
| Instance ID | `accessgrid-pg` |
| Password for `postgres` | generate one and keep it |
| Database version | PostgreSQL 16 |
| Region / zone | the region from step 0; single zone is fine for a demo |
| Machine | shared-core `db-f1-micro` for a demo, 2 vCPU for real use |
| Connections | **Public IP** is enough — Cloud Run connects over the Cloud SQL socket, not the network |

Then on the instance page:

1. **Databases -> Create database** -> `accessgrid`.
2. **Users -> Add user account** -> `accessgrid`, with a password containing
   none of `@ : / ? # &` (it goes inside a URL).
3. Copy the **Connection name** from the Overview tab. It looks like
   `my-project:asia-south1:accessgrid-pg`.

No extension setup is needed: migration `0001_extensions` runs
`CREATE EXTENSION IF NOT EXISTS postgis / vector / pg_trgm`, and Cloud SQL
users created through the console hold `cloudsqlsuperuser`, which may create
them. If that step ever fails, run those three statements once as `postgres`
from **Cloud SQL Studio**.

---

## 2. Store the secrets

**Security -> Secret Manager -> Create secret**, one per row:

| Secret name | Value |
| --- | --- |
| `accessgrid-secret-key` | output of `openssl rand -hex 32` |
| `accessgrid-database-url` | `postgresql+asyncpg://accessgrid:<password>@/accessgrid?host=/cloudsql/<CONNECTION_NAME>` |
| `accessgrid-gemini-key` | your Gemini API key — only needed for `AI_MODE=real` |

The `?host=/cloudsql/...` form is what asyncpg needs: an absolute `host` is
read as a unix socket directory, and the Cloud SQL connection attached in
step 5 mounts the socket there.

---

## 3. Connect GitHub and set up the build

**Cloud Run -> Deploy container -> Service**, then:

1. Select **Continuously deploy from a repository (source or function)** ->
   **Set up with Cloud Build**.
2. **Repository provider: GitHub** -> *Authenticate* -> install/authorise the
   **Google Cloud Build** GitHub App for `surajgharde/ACCESSGRID-AI` -> pick
   the repository -> **Next**.
3. Build configuration:
   - **Branch**: `^main$`
   - **Build type**: **Dockerfile**
   - **Source location**: `/Dockerfile`
4. **Save**.

Labels shift between console releases; the two choices that matter are
*Dockerfile* (not Buildpacks) and the `/Dockerfile` path at the repository
root. This writes a trigger you can edit later under
**Cloud Build -> Triggers**.

---

## 4. Configure the service

Still in the create-service form:

| Setting | Value |
| --- | --- |
| Service name | `accessgrid` |
| Region | the region from step 0 |
| Authentication | **Allow unauthenticated invocations** |
| Ingress | All |
| Container port | `8080` (the container honours `$PORT`) |
| Memory / CPU | **2 GiB / 1 CPU** — Shapely, NetworkX, nginx and uvicorn share the container |
| Request timeout | `300` seconds; inline AI analysis runs inside the request |
| CPU boost at startup | on |
| Min instances | `1` for a demo, so no cold start pays for `alembic upgrade head` |
| Max instances | `1` while `STORAGE_BACKEND=memory` — see step 7 before raising it |

**Variables & Secrets -> Variables**: copy the list from
[`env.yaml.example`](env.yaml.example) — `ENVIRONMENT`, `TRUST_PROXY_HEADERS`,
`COOKIE_SECURE`, `PUBLIC_BASE_URL`, `FRONTEND_BASE_URL`, `ALLOWED_ORIGINS`,
`TASK_DISPATCH`, `REDIS_ENABLED`, `STORAGE_BACKEND`, `AI_MODE`,
`SEED_DEMO_DATA`, `RUN_MIGRATIONS`, `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`.

Use a placeholder for the three URL variables on this first deploy; Cloud Run
only prints the service URL after the service exists, and step 6 sets the real
value.

**Variables & Secrets -> Secrets**, exposed **as environment variables**:

| Env var | Secret | Version |
| --- | --- | --- |
| `SECRET_KEY` | `accessgrid-secret-key` | latest |
| `DATABASE_URL` | `accessgrid-database-url` | latest |
| `GEMINI_API_KEY` | `accessgrid-gemini-key` | latest (only with `AI_MODE=real`) |

Cloud Run offers to grant the runtime service account
`roles/secretmanager.secretAccessor`; accept it.

---

## 5. Attach Cloud SQL

**Containers -> Connections -> Cloud SQL connections -> Add connection** ->
pick `accessgrid-pg`.

That mounts the socket at `/cloudsql/<CONNECTION_NAME>`, which is exactly what
the `DATABASE_URL` secret points at. Click **Create**.

The first build takes roughly 5-10 minutes: `pnpm install` and the Vite build,
then `pip install` for the backend.

---

## 6. Point the service at its own URL

Cloud Run shows the URL (`https://accessgrid-<hash>-<region>.a.run.app`) once
the first revision serves traffic. **Edit & deploy new revision**, set
`PUBLIC_BASE_URL`, `FRONTEND_BASE_URL` and `ALLOWED_ORIGINS` to it, deploy.
A custom domain goes under **Cloud Run -> Manage custom domains** later.

Verify:

```bash
SERVICE_URL=https://accessgrid-REPLACE-ME.a.run.app
curl -s  "$SERVICE_URL/health"       # {"status":"ok",...}
curl -s  "$SERVICE_URL/ready"        # per-dependency readiness
curl -sI "$SERVICE_URL/" | head -1   # 200, the SPA index.html
# then open $SERVICE_URL/docs for the OpenAPI UI through nginx
```

`/ready` is the one to read: it reports database, Redis and storage
separately, so a degraded dependency is stated rather than guessed. Logs live
under **Cloud Run -> accessgrid -> Logs**; a healthy boot prints
`accessgrid: alembic upgrade head`, then `accessgrid: API is up`, then nginx
access logs.

Recommended — **Containers -> Health checks -> Add liveness probe**, HTTP
`GET /health` every 30s. Without it Cloud Run only probes the port at startup,
and would keep an instance alive if uvicorn died behind nginx.

### Demo data

Seeding is a one-off command, deliberately not part of the entrypoint:
**Cloud Run -> Jobs -> Create job**, the same image as the service's current
revision, the same Cloud SQL connection and variables plus
`SEED_DEMO_DATA=true` and `DEMO_PASSWORD=<value>`, with **Container command**
`python` and **arguments** `-m`, `app.seed`. Execute it once.

---

## 7. What this topology leaves out

Limits of "one Cloud Run service", all of them visible in the code rather than
hidden:

- **No Celery worker and no beat.** `TASK_DISPATCH=inline` runs report
  analysis, AI verification and outbox dispatch inside the request
  (`backend/app/workers/dispatch.py`). The 15-second beat sweep that retries
  failed outbox events has no equivalent here; that retry path needs the
  Compose/VM stack in `deploy/gcp/`, or a second Cloud Run service running the
  worker.
- **`STORAGE_BACKEND=memory` keeps uploads inside the instance.** They
  disappear on every revision and are not shared between instances, which is
  why max-instances stays at 1. For durable media, create two GCS buckets and
  an **HMAC key** (Cloud Storage -> Settings -> Interoperability), then set
  `STORAGE_BACKEND=minio`, `S3_ENDPOINT_URL=https://storage.googleapis.com`,
  `S3_USE_SSL=true`, `S3_BUCKET` / `S3_PUBLIC_BUCKET` to the bucket names and
  `S3_ACCESS_KEY_ID` / `S3_SECRET_ACCESS_KEY` to the HMAC pair — the client
  already signs SigV4 with path-style addressing
  (`backend/app/services/storage.py`). Bucket auto-creation does not work over
  the GCS XML API, so create the buckets first; the one-line
  `storage_bootstrap_failed` warning at startup is expected.
- **`ENVIRONMENT=production` rejects the demo shortcuts.**
  `backend/app/core/config.py` refuses `STORAGE_BACKEND=memory` and
  `AI_MODE=test`/`demo` in production, and requires a non-default `SECRET_KEY`
  plus `COOKIE_SECURE=true`. Move to the GCS storage above and `AI_MODE=real`
  before flipping it.
- **Redis is off.** `REDIS_ENABLED=false` drops cross-instance rate limiting
  and live-stream fan-out. Memorystore needs a VPC connector or Direct VPC
  egress, then `REDIS_ENABLED=true` and `REDIS_URL=redis://<ip>:6379/0`.
- **SSE lasts as long as the request timeout.** `/api/v1/map/events` is
  proxied unbuffered, but Cloud Run cuts the request at the service timeout
  (300s here) and the client reconnects.
- **Migrations run at container start**, bounded by `MIGRATION_TIMEOUT`
  (120s) and **non-fatal**: if the database is unreachable the entrypoint logs
  the failure, still opens `$PORT`, and `/ready` returns 503 with
  `"database": {"ok": false}`. That is deliberate — a revision that never
  listens gives you only Cloud Run's generic "failed to start and listen on
  PORT" message, with the real cause buried. Set `MIGRATIONS_STRICT=true` to
  fail the revision instead. With one instance this is fine; before raising
  max-instances, set `RUN_MIGRATIONS=false` and run `alembic upgrade head` as
  a Cloud Run job per release so two instances cannot migrate at once.
- **`STORAGE_BACKEND` must be set.** Its default (`minio` at
  `localhost:9000`) is not reachable on Cloud Run and costs ~20s of startup
  time in connection retries before the bucket check gives up.

---

## 8. Day-two operations

| Task | Where |
| --- | --- |
| Deploy | `git push origin main` -> Cloud Build trigger -> new revision |
| Watch a build | **Cloud Build -> History** |
| Roll back | **Cloud Run -> Revisions -> Manage traffic** -> 100% to the previous revision |
| Config-only change | **Edit & deploy new revision** (no rebuild) |
| Gradual rollout | **Manage traffic** -> split between revisions |
| Build timeout | **Cloud Build -> Triggers -> Edit -> Timeout** -> raise to 1200s |

Local checks before pushing, no GCP credentials needed:

```bash
./deploy/cloudrun/validate.sh   # or: make cloudrun-validate
```

## Troubleshooting

| Symptom | Cause |
| --- | --- |
| Build fails with `permission denied` on `run.services.update` | the Cloud Build service account lacks **Cloud Run Admin** + **Service Account User**; grant both under **IAM** |
| Revision fails: *container failed to start and listen on PORT* | the API itself never came up. The entrypoint logs `accessgrid: environment=… database=…` and any warning about an unset `DATABASE_URL` or a missing `/cloudsql/…` socket before it touches the database, so read from the top of the revision's logs. A database problem alone no longer causes this — the revision starts and `/ready` reports it |
| Revision serves the SPA but `/ready` is 503 and every API call 500s | the service has no working database: `DATABASE_URL` unset or wrong, or the Cloud SQL connection from step 5 missing. The entrypoint's first log lines name which |
| `connection refused` or `No such file or directory` on `/cloudsql/...` | the Cloud SQL connection from step 5 is missing, or the connection name in `DATABASE_URL` is wrong |
| `CREATE EXTENSION ... permission denied` | run the three statements from `backend/migrations/versions/0001_extensions.py` once as `postgres` in Cloud SQL Studio |
| 502 from `/api/...` some time after a healthy deploy | uvicorn exited behind nginx; add the liveness probe from step 6 and check logs for a config `ValidationError` |
| SPA loads but every API call 404s | the revision was built before the root `Dockerfile` existed; rebuild from `main` |
