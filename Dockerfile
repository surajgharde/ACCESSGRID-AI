# syntax=docker/dockerfile:1
#
# ACCESSGRID AI — single-container image for Cloud Run.
#
# This is the Dockerfile that Cloud Run's "continuously deploy from a
# repository" flow builds (source: GitHub repo, Dockerfile path: /Dockerfile).
# It bundles the canonical web client and the FastAPI API into one image:
# nginx listens on $PORT and proxies /api/* to uvicorn on loopback, so the
# service needs no CORS, no second URL and no reverse proxy of its own.
#
# The multi-container paths are unchanged: backend/Dockerfile and
# client/Dockerfile still build the separate images used by compose.yaml,
# deploy/docker/ and deploy/gcp/.
#
# Build context is the repository root. See deploy/cloudrun/README.md.

# ------------------------------------------------------------------ web build
FROM node:24-alpine AS web
WORKDIR /web

RUN corepack enable
COPY client/package.json client/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY client/ ./
# VITE_API_BASE is intentionally unset: the client defaults to the same-origin
# /api/v1 prefix, which is what nginx serves in this image.
RUN pnpm run build

# -------------------------------------------------------------------- runtime
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app \
    PORT=8080 \
    API_PORT=8000 \
    RUN_MIGRATIONS=true

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        gettext-base \
        nginx \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 accessgrid

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/alembic.ini ./alembic.ini
COPY backend/migrations ./migrations
COPY backend/app ./app

COPY --from=web /web/dist /srv/www
COPY deploy/cloudrun/nginx.conf.template /etc/nginx/templates/accessgrid.conf.template
COPY deploy/cloudrun/entrypoint.sh /usr/local/bin/accessgrid-entrypoint
RUN chmod +x /usr/local/bin/accessgrid-entrypoint

USER accessgrid

# Documentation only; Cloud Run routes to $PORT.
EXPOSE 8080

ENTRYPOINT ["/usr/local/bin/accessgrid-entrypoint"]
