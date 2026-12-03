#!/usr/bin/env bash
# Offline checks for the portable Docker deployment assets.  Builds nothing and
# contacts no cloud provider; safe to run in CI.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

echo "== shell syntax =="
bash -n "$HERE/deploy.sh"
bash -n "$HERE/validate.sh"
echo "ok"

echo "== referenced build contexts =="
ROOT="$(cd "$HERE/../.." && pwd)"
for f in backend/Dockerfile client/Dockerfile infrastructure/docker/Dockerfile.db \
         infrastructure/nginx/accessgrid.conf; do
  if [ ! -f "$ROOT/$f" ]; then
    echo "missing: $f" >&2
    exit 1
  fi
done
echo "ok"

echo "== .env.example covers every required variable =="
# Variables compose.yaml declares mandatory with the ${VAR:?...} form.
required="$(grep -oE '\$\{[A-Z_]+:\?' "$HERE/compose.yaml" | tr -d '${:?' | sort -u)"
missing=""
for var in $required; do
  grep -qE "^${var}=" "$HERE/.env.example" || missing="$missing $var"
done
if [ -n "$missing" ]; then
  echo "absent from .env.example:$missing" >&2
  exit 1
fi
echo "ok"

if ! command -v docker >/dev/null 2>&1; then
  echo "docker not available; skipped Compose and Caddy validation"
  echo "validation complete (partial)"
  exit 0
fi

echo "== compose interpolation =="
cp "$HERE/compose.yaml" "$HERE/Caddyfile" "$WORK/"
cat > "$WORK/.env" <<'EOF'
SITE_ADDRESS=:80
MEDIA_SITE_ADDRESS=:9000
POSTGRES_USER=accessgrid
POSTGRES_PASSWORD=validate-only
POSTGRES_DB=accessgrid
S3_ACCESS_KEY_ID=accessgrid
S3_SECRET_ACCESS_KEY=validate-only
EOF
# Build contexts resolve relative to the compose file, so validate in place and
# point Compose at the temporary env file instead of copying the repository.
(cd "$HERE" && docker compose --env-file "$WORK/.env" config >/dev/null)
echo "ok"

# The daemon is needed from here on; skip rather than fail when it is absent.
if ! docker info >/dev/null 2>&1; then
  echo "docker daemon not running; skipped Caddy validation"
  echo "validation complete (partial)"
  exit 0
fi

echo "== caddy config =="
for addr in "accessgrid.example.test media.accessgrid.example.test" ":80 :9000"; do
  set -- $addr
  docker run --rm \
    -e SITE_ADDRESS="$1" \
    -e MEDIA_SITE_ADDRESS="$2" \
    -v "$HERE/Caddyfile:/etc/caddy/Caddyfile:ro" \
    caddy:2-alpine caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null
done
echo "ok"

echo "validation complete"
