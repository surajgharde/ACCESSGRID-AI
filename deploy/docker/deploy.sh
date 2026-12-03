#!/usr/bin/env bash
# Build and start the portable Docker deployment, then wait for readiness.
#
#   ./deploy.sh            build changed layers and roll the stack forward
#   ./deploy.sh --pull     also refresh base images (postgis, node, nginx, caddy)
#   ./deploy.sh --no-build reuse the images already built
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"

BUILD=1
PULL=()
for arg in "$@"; do
  case "$arg" in
    --pull) PULL=(--pull) ;;
    --no-build) BUILD=0 ;;
    -h|--help) sed -n '2,6p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unknown argument: $arg" >&2; exit 2 ;;
  esac
done

if [ ! -f .env ]; then
  echo "Missing deploy/docker/.env. Copy .env.example and fill in the values." >&2
  exit 1
fi

# Placeholders left in .env fail the deployment rather than booting an
# installation with a known-insecure secret.
if grep -Eq '^[A-Z_]+=(replace-me|replace-with)' .env; then
  echo "These .env values are still placeholders:" >&2
  grep -En '^[A-Z_]+=(replace-me|replace-with)' .env | sed 's/=.*/=.../' >&2
  exit 1
fi

# Catch interpolation and syntax errors before anything is built.
docker compose config >/dev/null

if [ "$BUILD" -eq 1 ]; then
  echo "== building images =="
  docker compose build "${PULL[@]}"
fi

echo "== starting stack =="
docker compose up -d --remove-orphans

wait_healthy() {
  local service="$1" attempts="${2:-90}" cid status
  for _ in $(seq 1 "$attempts"); do
    cid="$(docker compose ps -q "$service" 2>/dev/null || true)"
    if [ -n "$cid" ]; then
      status="$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$cid" 2>/dev/null || echo unknown)"
      case "$status" in
        healthy|running) echo "$service: $status"; return 0 ;;
        exited|dead) echo "$service: $status" >&2; return 1 ;;
      esac
    fi
    sleep 2
  done
  echo "$service did not become healthy in time" >&2
  return 1
}

echo "== waiting for readiness =="
for service in db redis backend frontend; do
  if ! wait_healthy "$service"; then
    echo "Inspect the failure with: docker compose logs $service" >&2
    exit 1
  fi
done

# /ready reports database, Redis and storage connectivity, so it is the real
# check that migrations ran and the dependencies answer.
if ! docker compose exec -T backend python -c \
  "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/ready', timeout=10).status == 200 else 1)"; then
  echo "Backend is up but /ready failed. Check: docker compose logs backend" >&2
  exit 1
fi

site="$(grep -E '^SITE_ADDRESS=' .env | head -1 | cut -d= -f2-)"
case "$site" in
  :*) url="http://localhost${site}" ;;
  *)  url="https://${site}" ;;
esac

echo
echo "Deployment ready."
echo "  Application : ${url}"
echo "  Health      : ${url}/health"
echo "  API         : ${url}/api/v1"
echo "  Logs        : docker compose -f $(pwd)/compose.yaml logs -f backend"
echo
echo "The OpenAPI docs are not proxied publicly. Reach them over a tunnel:"
echo "  docker compose -f $(pwd)/compose.yaml exec backend \\"
echo "    python -c \"import urllib.request;print(urllib.request.urlopen('http://127.0.0.1:8000/openapi.json').read().decode()[:200])\""
