# GCP deployment (repo-connected Cloud Build → single VM)

This path deploys the **same Compose stack that is tested locally** to one
Compute Engine VM. It intentionally does not split the backend into Cloud Run:
the application depends on a long-lived Celery worker/beat, MinIO object
storage, Redis and an SSE stream, and the browser session/CSRF flow assumes a
single origin.

```
GitHub repo
   │  push / manual build
   ▼
Cloud Build (build db + backend + frontend images)
   │  docker push + IAP SSH deploy
   ▼
Artifact Registry ──────────────► Compute Engine VM
                                   Caddy :443 ──► frontend (Nginx) ──► backend
                                   media.<domain> ──► MinIO
                                   backend ──► Postgres + Redis + Celery
                                   /mnt/accessgrid-data (Docker volumes)
```

Terraform creates the VM, static IP, firewall, service account, Secret Manager
runtime environment, Artifact Registry repository, snapshot policy, Cloud Build
trigger (optional) and uptime check (HTTPS only).

## What is and is not production-grade

This is a single-VM deployment. It is appropriate for a hackathon demo, a
pilot, or a small municipality. It is **not** highly available: the VM, Caddy,
PostgreSQL and MinIO are single points of failure. Daily disk snapshots are
crash-consistent, not a replacement for tested logical database backups.

The demo profile is deliberately synthetic and labelled. Do not present its
records as real municipal activity.

## Prerequisites

- A GCP project with billing enabled and permission to create the resources
  above (Project Owner or an equivalent role set).
- `gcloud` authenticated against the project.
- Terraform >= 1.5 (this repository was authored with Terraform 1.7).
- A GitHub repository containing this code.
- Optional but recommended: a DNS name you control, for example
  `accessgrid.example.org`.

## 1. Connect the repository to Cloud Build

In the Google Cloud console:

1. Go to **Cloud Build → Triggers → Connect repository**.
2. Choose **GitHub (Cloud Build GitHub App)**, authorize/install the app and
   select this repository.

Terraform can then create a push trigger. If you prefer not to have Terraform
create it, set `create_trigger = false` and create a trigger manually with:

- Event: push to a branch (`main` by default)
- Configuration: Cloud Build configuration file
- Location: `deploy/gcp/cloudbuild.yaml`

Terraform creates a dedicated `${name}-cb` build service account and selects it
for both the trigger and the generated manual build command. It grants Artifact
Registry write, logging, IAP tunnel, OS Login admin, Compute permissions and
Service Account User on the VM runtime identity. The operator creating/running
builds also needs `iam.serviceAccounts.actAs` on the build identity.

This avoids relying on the legacy default identity, which is not available in
all projects. See Google's [build identity documentation](https://docs.cloud.google.com/build/docs/securing-builds/configure-user-specified-service-accounts)
and [OS Login requirements](https://docs.cloud.google.com/compute/docs/oslogin/set-up-oslogin).
A manually created trigger must select the `build_service_account` Terraform output.

## 2. Configure Terraform

```bash
cd infrastructure/gcp
cp terraform.tfvars.example terraform.tfvars
# edit project_id, domain, GitHub owner/repo, and optionally gemini_api_key
terraform init
terraform plan
terraform apply
```

Recommended settings:

| Variable | Demo | Production |
|---|---|---|
| `deployment_mode` | `demo` | `production` |
| `domain` | empty (HTTP) or your DNS name | **required** |
| `gemini_api_key` | empty → labelled test fixtures | real key → `AI_MODE=real` |
| `demo_password` | empty → generated | ignored (no seed) |
| `github_owner`/`github_repo` | set after repo connection | set after repo connection |
| `machine_type` | `e2-standard-2` | `e2-standard-2` or larger |
| `snapshot_retention_days` | 14 | 14–30 |

If `deployment_mode = "production"` and `domain = ""`, Terraform refuses to
create the runtime secret, because production session cookies must be `Secure`.

### State contains secrets

Prefer `export TF_VAR_gemini_api_key=...` over writing the key into
`terraform.tfvars`; the key still enters state and Secret Manager.

Terraform generates the database password, application secret, MinIO secret
and demo password. The rendered runtime `.env` is stored in a Secret Manager
version, but the generated values also live in Terraform state.

For anything beyond a throwaway demo, configure the optional GCS backend:

```bash
# create an encrypted, access-controlled bucket first
cp backend.tf.example backend.tf
# edit the bucket, then
terraform init -migrate-state
```

Restrict access to the bucket and to Secret Manager. Never commit
`terraform.tfvars` or state files.

## 3. DNS and HTTPS

If `domain` is set, create these A records at your DNS provider:

```
<domain>          → static_ip
media.<domain>    → static_ip
```

`terraform output dns_records` prints the exact values. Caddy obtains and renews
Let's Encrypt certificates automatically after DNS resolves and ports 80/443
are reachable. If you front the VM with a proxying CDN, ensure HTTP-01
validation can reach Caddy or switch to a DNS challenge configuration.

With no domain, the deployment runs over plain HTTP on the static IP and opens
port 9000 for media. That mode is for demos only.

## 4. First image build and deploy

`terraform apply` creates the VM before any images exist. The VM boots, mounts
the data disk and installs Docker, but the stack stays down until the first
build. Run one of:

```bash
# from the repository root: build and deploy immediately
terraform -chdir=infrastructure/gcp output -raw manual_build_command | bash
```

or push a commit to the branch configured in the trigger.

The build:

1. builds `db`, `backend` and `frontend` images;
2. pushes them to Artifact Registry with the Cloud Build build ID as the tag;
3. SSHes to the VM through IAP and runs `/opt/accessgrid/deploy.sh`;
4. waits for the VM bootstrap completion marker, `/ready` (database + Redis +
   storage), and the frontend health check before succeeding.

Deployments hold an exclusive VM lock. `release.env` is promoted only after
health checks succeed; a failed pull does not replace the last successful tag.
A failed rollout after containers start may leave a partially updated stack;
inspect logs and use the documented rollback procedure (database migrations are
not automatically reversed).

Check:

```bash
terraform -chdir=infrastructure/gcp output app_url
curl -fsS "$(terraform -chdir=infrastructure/gcp output -raw app_url)/health"
```

## 5. Demo sign-in

The deploy script runs the idempotent demo seed automatically when
`SEED_DEMO_DATA=true`. Every demo account shares the generated password:

```bash
terraform -chdir=infrastructure/gcp output -raw demo_password
```

Emails (all synthetic):

- `citizen@demo.example.com` — citizen reporting and confirmation
- `officer@demo.example.com` — municipal officer
- `admin@demo.example.com` — municipal admin
- `platform@demo.example.com` — platform admin

AI runs in the labelled deterministic test mode. It never claims to be real
Gemini output. The demo password is applied when the demo accounts are first
seeded; changing `demo_password` later does not reset existing accounts.

## 6. Production first-run bootstrap

Production does **not** run the demo seed. After the first successful deploy,
create the first city and platform administrator. Sign in to the VM:

```bash
terraform -chdir=infrastructure/gcp output -raw ssh_command
```

Then on the VM:

```bash
cd /opt/accessgrid

# Interactive password prompt (omit -T so getpass can read the terminal)
sudo docker compose --env-file .env --env-file release.env exec backend \
  python -m app.bootstrap create-admin \
  --email admin@your-domain.example \
  --full-name "Platform Administrator"

# Supply the real, verified city boundary. Use an EPSG:4326 POLYGON.
sudo docker compose --env-file .env --env-file release.env exec backend \
  python -m app.bootstrap init-city \
  --code YOURCITY \
  --name "Your City" \
  --state "Your State" \
  --center-lat 0.0 \
  --center-lon 0.0 \
  --boundary-wkt 'SRID=4326;POLYGON((...))'
```

`init-city` creates a citywide ward/jurisdiction and generic department routing
records so that location resolution and routing work. **You must verify the
boundary and department structure against official municipal data.** It does
not create officers or citizens. Sign in as the platform administrator to
provision municipal officers, or create the first municipal admin through
`/admin`.

If `AI_MODE=disabled` (no Gemini key), AI analysis fails visibly and can be
retried after a key is configured; it never silently switches to synthetic
output.

**Do not switch an existing demo database to production mode.** Terraform
changes the application environment, but it does not delete previously seeded
demo rows, demo accounts or synthetic media. Use a fresh data disk/database for
a real deployment, or remove demo data through a reviewed maintenance process.

## 7. Operations

Useful commands over IAP:

```bash
# status and logs
sudo docker compose --env-file .env --env-file release.env ps
sudo docker compose --env-file .env --env-file release.env logs -f backend

# restart without rebuilding
sudo docker compose --env-file .env --env-file release.env restart backend worker beat

# refresh the runtime environment from Secret Manager and recreate services
sudo /opt/accessgrid/deploy.sh

# deploy a specific previous tag (rollback)
sudo /opt/accessgrid/deploy.sh \
  us-central1-docker.pkg.dev/PROJECT/accessgrid \
  PREVIOUS_BUILD_ID
```

The data disk is mounted at `/mnt/accessgrid-data`; Docker's data-root is
`/mnt/accessgrid-data/docker`, so Postgres, Redis, MinIO and Caddy state all
survive container and VM restarts. A daily snapshot policy runs at 03:00 UTC
with the configured retention. Snapshots are crash-consistent; for stronger
guarantees, add a scheduled `pg_dump` to a separate bucket and test restores.

Secret rotation:

- Editing `gemini_api_key` or other non-database settings in Terraform creates
  a new Secret Manager version.
- Run `sudo /opt/accessgrid/deploy.sh` (no arguments) to refresh `.env` and
  recreate the stack.
- Rotating `SECRET_KEY` invalidates existing sessions.
- Do not rotate `POSTGRES_PASSWORD` in Terraform alone; the existing database
  role password must be changed in PostgreSQL as well.

## 8. Health, logs and alerts

- `/health` is a liveness endpoint; `/ready` checks database, Redis and object
  storage. The deploy script gates on `/ready`.
- When `domain` is set and `enable_uptime_check = true`, Cloud Monitoring
  creates an HTTPS uptime check for `/health`.
- Container logs use bounded JSON files and are available through
  `docker compose logs`. They are not automatically shipped to Cloud Logging;
  add the Ops Agent or a logging driver if you need centralized logs.

## 9. Security properties of this path

- Only 80/443 are public; 9000 is public only in the HTTP demo profile.
- Postgres, Redis, MinIO and the API are never published on the host.
- SSH is reachable only through IAP (`35.235.240.0/20`) with OS Login.
- Runtime secrets are fetched from Secret Manager by the VM service account;
  the VM has no Secret Manager write access.
- Docker volumes live on an attached disk with daily snapshots.
- Caddy adds HSTS and security headers in TLS mode. The backend enforces
  secure cookies in production.
- The VM runs Docker containers with `no-new-privileges` for application
  services; it is still a single trust boundary. For higher-assurance
  deployments, move Postgres/Redis to managed services and split worker roles.

## 9. Troubleshooting

- **Cloud Build cannot push/pull or SSH:** confirm the trigger uses the project's
  default Cloud Build service account and that Terraform's IAM bindings applied.
  Some projects execute builds under the Cloud Build service agent; if so, grant
  the same Artifact Registry, logging, IAP, Compute and OS Login roles to
  `service-<project-number>@gcp-sa-cloudbuild.iam.gserviceaccount.com`.
- **First deploy says `/opt/accessgrid/deploy.sh` is missing:** the VM startup
  script is still installing Docker/fetching config. Cloud Build retries for up
  to 15 minutes; check `/var/log/accessgrid-startup.log` over SSH.
- **Caddy serves HTTP but not HTTPS:** both `domain` and `media.<domain>` need
  A records to the static IP, and inbound 80/443 must be allowed. Check
  `docker compose logs caddy`.
- **The app starts but media links fail:** verify
  `S3_PUBLIC_ENDPOINT_URL` is the browser-reachable Caddy media host and that
  the media DNS name resolves. The backend signs URLs with its own HTTPS client;
  internal MinIO traffic stays on the internal network.
- **Login cookies do not stick:** production requires HTTPS and
  `COOKIE_SECURE=true`. Do not run production on the plain HTTP IP profile.
- **A new image tag is not live:** `deploy.sh` must run; pushing code only
  creates an image if the Cloud Build trigger is connected and firing.

## 10. Limitations

- Single VM, no autoscaling or HA.
- No managed Postgres/Redis; no automated logical backups beyond disk
  snapshots.
- Demo HTTP mode has no TLS and is not suitable for real data.
- Expo native device launch is a separate, still-device-untested path; see
  `client/expo/README.md`.
- Real Gemini inference, live OSM import and native Expo Go behavior are not
  claimed as verified here; see the repository's `BUILD_PROGRESS.md`.

## Validation status

The Terraform and CI path in this repository is validated with `terraform fmt`,
`terraform validate`, `docker compose config`, Caddy configuration validation
and a local Compose run. It has **not** been applied to a real GCP project in
this environment (no GCP credentials were available). Treat the first real
`terraform apply` as an operator-supervised deployment, not a proven cloud
result.
