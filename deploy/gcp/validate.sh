#!/bin/bash
# Local/CI validation for the GCP deployment assets. Does not contact GCP.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

echo "== shell syntax =="
bash -n "$ROOT/deploy/gcp/deploy.sh"
bash -n "$ROOT/deploy/gcp/fetch-env.sh"
echo "ok"

echo "== release bookkeeping =="
python3 "$ROOT/scripts/test-deploy.py"

echo "== compose interpolation =="
mkdir -p "$WORK/compose"
cp "$ROOT/deploy/gcp/compose.yaml" "$WORK/compose/"
cp "$ROOT/deploy/gcp/Caddyfile.tls" "$WORK/compose/"
cp "$ROOT/deploy/gcp/Caddyfile.http" "$WORK/compose/"
cat > "$WORK/compose/.env" <<'EOF'
IMAGE_PREFIX=local/accessgrid
IMAGE_TAG=validate
POSTGRES_USER=accessgrid
POSTGRES_PASSWORD=validate-only
POSTGRES_DB=accessgrid
S3_ACCESS_KEY_ID=accessgrid
S3_SECRET_ACCESS_KEY=validate-only
CADDY_MODE=http
DOMAIN=
MEDIA_DOMAIN=
EOF
if command -v docker >/dev/null 2>&1; then
  (
    cd "$WORK/compose"
    docker compose --env-file .env config >/dev/null
  )
  echo "ok"

  echo "== caddy config =="
  docker run --rm \
    -v "$WORK/compose/Caddyfile.http:/etc/caddy/Caddyfile:ro" \
    caddy:2-alpine caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null
  docker run --rm -e DOMAIN=accessgrid.example.test \
    -v "$WORK/compose/Caddyfile.tls:/etc/caddy/Caddyfile:ro" \
    caddy:2-alpine caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null
  echo "ok"
else
  echo "docker not available; skipped compose and Caddy validation"
fi

if command -v terraform >/dev/null 2>&1; then
  echo "== terraform =="
  (
    cd "$ROOT/infrastructure/gcp"
    terraform fmt -check -recursive
    terraform init -backend=false -input=false >/dev/null
    terraform validate
  )
else
  echo "terraform not available; skipped Terraform validation"
fi

echo "deployment validation complete"
