#!/bin/bash
# Pull a released image tag and roll the VM stack forward.
# Usage (from Cloud Build): sudo /opt/accessgrid/deploy.sh <image-prefix> <tag>
# Usage (refresh env only): sudo /opt/accessgrid/deploy.sh
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$APP_DIR"

# Serialize releases from overlapping Cloud Build runs.
exec 9>"$APP_DIR/deploy.lock"
flock -x 9
trap 'rm -f "$APP_DIR/release.env.pending"' EXIT

if [ -f "$APP_DIR/release.env" ]; then
  # shellcheck source=/dev/null
  . "$APP_DIR/release.env"
fi

if [ "$#" -ge 2 ]; then
  IMAGE_PREFIX="$1"
  IMAGE_TAG="$2"
fi

if ! [[ "${IMAGE_PREFIX:-}" =~ ^[a-z0-9][a-z0-9._:/-]*$ ]]; then
  echo "Invalid or missing IMAGE_PREFIX" >&2
  exit 1
fi
if ! [[ "${IMAGE_TAG:-}" =~ ^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$ ]]; then
  echo "Invalid or missing IMAGE_TAG" >&2
  exit 1
fi
if [ "$IMAGE_TAG" = "bootstrap" ] && [ "$#" -lt 2 ]; then
  echo "No release has been deployed yet; run a Cloud Build first" >&2
  exit 1
fi

umask 077
cat > "$APP_DIR/release.env.pending" <<EOF
IMAGE_PREFIX=$IMAGE_PREFIX
IMAGE_TAG=$IMAGE_TAG
EOF

"$APP_DIR/fetch-env.sh"

REGISTRY="${IMAGE_PREFIX%%/*}"
if [[ "$REGISTRY" == *.pkg.dev ]]; then
  TOKEN=""
  for _ in $(seq 1 20); do
    TOKEN="$(curl -fsS \
      -H "Metadata-Flavor: Google" \
      "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token" \
      | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])' 2>/dev/null || true)"
    [ -n "$TOKEN" ] && break
    sleep 2
  done
  if [ -z "$TOKEN" ]; then
    echo "Could not obtain a VM metadata token for Artifact Registry" >&2
    exit 1
  fi
  printf '%s' "$TOKEN" | docker login -u oauth2accesstoken --password-stdin "https://$REGISTRY" >/dev/null
fi

COMPOSE=(docker compose --env-file .env --env-file release.env.pending)

echo "Deploying $IMAGE_PREFIX at tag $IMAGE_TAG"
"${COMPOSE[@]}" pull
"${COMPOSE[@]}" up -d --remove-orphans

READY=0
for _ in $(seq 1 72); do
  if "${COMPOSE[@]}" exec -T backend python -c \
    "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/ready', timeout=5)" \
    >/dev/null 2>&1; then
    READY=1
    break
  fi
  sleep 5
done

if [ "$READY" -ne 1 ]; then
  echo "Backend did not become ready; recent logs follow" >&2
  "${COMPOSE[@]}" ps || true
  "${COMPOSE[@]}" logs --tail=200 backend db redis minio caddy || true
  exit 1
fi

if grep -q '^SEED_DEMO_DATA=true$' "$APP_DIR/.env"; then
  echo "Seeding labelled demo data (idempotent)"
  "${COMPOSE[@]}" run --rm --no-deps backend python -m app.seed
fi

if ! "${COMPOSE[@]}" exec -T frontend wget -q -O /dev/null http://127.0.0.1/; then
  echo "Frontend container is not serving HTTP" >&2
  "${COMPOSE[@]}" logs --tail=100 frontend caddy || true
  exit 1
fi

if ! "${COMPOSE[@]}" ps --status running | grep -q 'caddy'; then
  echo "Caddy is not running" >&2
  "${COMPOSE[@]}" logs --tail=100 caddy || true
  exit 1
fi

mv "$APP_DIR/release.env.pending" "$APP_DIR/release.env"
COMPOSE=(docker compose --env-file .env --env-file release.env)

systemctl reset-failed accessgrid >/dev/null 2>&1 || true
systemctl start accessgrid >/dev/null 2>&1 || true
"${COMPOSE[@]}" ps
echo "Deployment healthy at tag $IMAGE_TAG"
