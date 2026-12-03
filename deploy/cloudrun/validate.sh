#!/bin/bash
# Local/CI validation for the Cloud Run deployment assets. Does not contact GCP.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

PYTHON="$(command -v python3 || command -v python || true)"
if [ -z "$PYTHON" ]; then
  echo "python3 (or python) is required" >&2
  exit 1
fi

echo "== shell syntax =="
sh -n "$ROOT/deploy/cloudrun/entrypoint.sh"
echo "ok"

echo "== Dockerfile build inputs =="
for path in \
  client/package.json \
  client/pnpm-lock.yaml \
  backend/requirements.txt \
  backend/alembic.ini \
  backend/migrations \
  backend/app \
  deploy/cloudrun/nginx.conf.template \
  deploy/cloudrun/entrypoint.sh
do
  if [ ! -e "$ROOT/$path" ]; then
    echo "missing build input: $path" >&2
    exit 1
  fi
done
# The image is built from the repository root; .dockerignore must not drop the
# client sources or the backend package.
"$PYTHON" - "$ROOT" <<'PY'
import sys
from pathlib import Path

root = Path(sys.argv[1])
patterns = [
    line.strip()
    for line in (root / ".dockerignore").read_text().splitlines()
    if line.strip() and not line.startswith("#")
]
forbidden = {"client", "client/", "backend", "backend/", "deploy", "deploy/"}
clashes = sorted(set(patterns) & forbidden)
if clashes:
    print(f".dockerignore excludes build inputs: {clashes}", file=sys.stderr)
    sys.exit(1)
print("ok")
PY

echo "== nginx config renders =="
if command -v envsubst >/dev/null 2>&1; then
  PORT=8080 API_PORT=8000 envsubst '${PORT} ${API_PORT}' \
    < "$ROOT/deploy/cloudrun/nginx.conf.template" > "$WORK/nginx.conf"
else
  "$PYTHON" - "$ROOT/deploy/cloudrun/nginx.conf.template" > "$WORK/nginx.conf" <<'PY'
import sys

with open(sys.argv[1], encoding="utf-8") as handle:
    text = handle.read()
sys.stdout.write(text.replace("${PORT}", "8080").replace("${API_PORT}", "8000"))
PY
fi
if grep -n '\${' "$WORK/nginx.conf"; then
  echo "unsubstituted placeholder left in the rendered config" >&2
  exit 1
fi
grep -q "listen 8080;" "$WORK/nginx.conf"
grep -q "server 127.0.0.1:8000;" "$WORK/nginx.conf"
# Runtime nginx variables must survive substitution.
grep -q 'proxy_set_header Host \$host;' "$WORK/nginx.conf"
echo "ok"

if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
  echo "== nginx -t =="
  # Git Bash rewrites container-side absolute paths, so disable that for this
  # call and hand Docker a native source path.
  SRC="$WORK/nginx.conf"
  if command -v cygpath >/dev/null 2>&1; then
    SRC="$(cygpath -w "$SRC")"
  fi
  MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*' docker run --rm \
    -v "$SRC:/etc/accessgrid-nginx.conf:ro" \
    nginx:1.27-alpine \
    sh -c 'mkdir -p /tmp/nginx /srv/www && nginx -t -c /etc/accessgrid-nginx.conf' >/dev/null
  echo "ok"
else
  echo "docker not available; skipped nginx -t"
fi

echo "== env.yaml.example =="
"$PYTHON" - "$ROOT/deploy/cloudrun/env.yaml.example" <<'PY'
import re
import sys

required = {
    "ENVIRONMENT",
    "TRUST_PROXY_HEADERS",
    "COOKIE_SECURE",
    "PUBLIC_BASE_URL",
    "FRONTEND_BASE_URL",
    "ALLOWED_ORIGINS",
    "DATABASE_URL",
    "TASK_DISPATCH",
    "REDIS_ENABLED",
    "STORAGE_BACKEND",
    "AI_MODE",
    "RUN_MIGRATIONS",
}
keys = set()
for line in open(sys.argv[1], encoding="utf-8"):
    match = re.match(r"^([A-Z0-9_]+):\s", line)
    if match:
        keys.add(match.group(1))
missing = sorted(required - keys)
if missing:
    print(f"env.yaml.example is missing: {missing}", file=sys.stderr)
    sys.exit(1)
print("ok")
PY

echo "cloud run validation complete"
