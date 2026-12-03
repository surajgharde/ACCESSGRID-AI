# Portable Docker deployment

A production stack that builds every image from the Dockerfiles in this
repository and runs on any host with Docker and the Compose plugin — a VPS, an
on-prem server, or a workstation. No cloud registry, Cloud Build or Terraform
is involved.

| Deployment | Use it when |
| --- | --- |
| `compose.yaml` at the repository root | Local development; publishes every service port for debugging. |
| `deploy/docker/` (this directory) | Self-hosting anywhere. Builds from source, publishes only the edge proxy. |
| `deploy/gcp/` | GCP with repo-connected Cloud Build, Artifact Registry and Terraform. |

## What runs

Eight containers on one private Compose network:

- `caddy` — the only container with published ports (80, 443, 9000). Terminates
  TLS and proxies to the frontend and to MinIO for media.
- `frontend` — Nginx serving the built client; proxies `/api` to the backend.
- `backend` — FastAPI under Uvicorn. Applies Alembic migrations and creates the
  MinIO buckets at startup, so `worker` and `beat` wait for it to report healthy.
- `worker`, `beat` — Celery worker and scheduler on the backend image.
- `db` — PostgreSQL 16 with PostGIS and pgvector (`infrastructure/docker/Dockerfile.db`).
- `redis` — cache, Celery broker and result backend.
- `minio` — S3-compatible media storage.

PostgreSQL, Redis and MinIO publish no host ports and are unreachable from
outside the host. Data lives in the named volumes `pgdata`, `redisdata`,
`miniodata`, `caddy_data` and `caddy_config`.

## Deploy

```bash
cd deploy/docker
cp .env.example .env
# Fill in every "replace-me" value; deploy.sh refuses to start otherwise.
#   openssl rand -hex 32    generates SECRET_KEY and the MinIO secret
./deploy.sh
```

`deploy.sh` validates the Compose file, builds the images, starts the stack,
waits for each service to become healthy, and finally checks the backend's
`/ready` endpoint, which exercises the database, Redis and storage connections.

```bash
./deploy.sh --pull       # also refresh base images
./deploy.sh --no-build   # restart using images already built
```

## HTTPS and plain HTTP

`SITE_ADDRESS` decides the scheme, and the media origin must agree with it.

HTTPS with an automatic Let's Encrypt certificate — ports 80 and 443 must be
reachable from the internet for the ACME challenge, and both DNS names must
point at the host:

```ini
SITE_ADDRESS=accessgrid.example.com
MEDIA_SITE_ADDRESS=media.accessgrid.example.com
S3_PUBLIC_ENDPOINT_URL=https://media.accessgrid.example.com
ALLOWED_ORIGINS=https://accessgrid.example.com
PUBLIC_BASE_URL=https://accessgrid.example.com
FRONTEND_BASE_URL=https://accessgrid.example.com
COOKIE_SECURE=true
```

Plain HTTP, for a LAN or demo host without a domain. The backend refuses to
boot in production with insecure cookies, so this mode also requires
`ENVIRONMENT=development`:

```ini
ENVIRONMENT=development
COOKIE_SECURE=false
SITE_ADDRESS=:80
MEDIA_SITE_ADDRESS=:9000
S3_PUBLIC_ENDPOINT_URL=http://<host-ip>:9000
ALLOWED_ORIGINS=http://<host-ip>
PUBLIC_BASE_URL=http://<host-ip>
FRONTEND_BASE_URL=http://<host-ip>
```

`S3_PUBLIC_ENDPOINT_URL` is the origin written into presigned media URLs. If it
does not match what the browser can reach, report photos, video and audio fail
to load while the rest of the application works.

## Configuration notes

- Internal service URLs — the database host, Redis, Celery and the MinIO
  endpoint — are set in `compose.yaml` and must not be repeated in `.env`.
- `ENVIRONMENT=production` rejects a default `SECRET_KEY`, `COOKIE_SECURE=false`,
  `STORAGE_BACKEND=memory` and the `test`/`demo` AI modes. `AI_MODE=real`
  requires `GEMINI_API_KEY`; the backend fails fast rather than falling back.
- `MINIO_BROWSER=off` keeps the MinIO console disabled. Administer MinIO over an
  SSH tunnel, not a published port.
- Bind published ports to `127.0.0.1` with `HTTP_BIND`/`HTTPS_BIND`/`MEDIA_BIND`
  when another proxy on the host fronts this stack.

## Operate

```bash
cd deploy/docker

docker compose ps                        # service and health status
docker compose logs -f backend worker    # follow application logs
docker compose exec backend alembic current
docker compose restart backend worker beat
docker compose down                      # stop, keeping volumes
```

Upgrade to a new commit:

```bash
git pull
./deploy.sh            # rebuilds, migrates and rolls the stack forward
```

Back up the database and media:

```bash
docker compose exec -T db pg_dump -U "$POSTGRES_USER" accessgrid | gzip > accessgrid-$(date +%F).sql.gz
docker run --rm -v accessgrid_miniodata:/data -v "$PWD:/backup" alpine \
  tar czf /backup/minio-$(date +%F).tar.gz -C /data .
```

`docker compose down -v` deletes the volumes and every report, media file and
account with them. Take a backup first.

## Validate without deploying

```bash
./validate.sh
```

Checks shell syntax, that the Dockerfiles and Nginx config it references exist,
that `.env.example` covers every variable `compose.yaml` marks required, and —
when Docker is available — Compose interpolation and the Caddyfile in both TLS
and HTTP modes. It builds nothing and contacts no cloud provider.
