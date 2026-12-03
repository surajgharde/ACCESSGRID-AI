#!/bin/sh
# Container entrypoint for the single-service Cloud Run deployment.
#
#   nginx  :$PORT   -> static SPA, /api/* and /health proxied to uvicorn
#   uvicorn :$API_PORT (loopback only)
#
# Startup rules, both learned from Cloud Run's failure modes:
#
#   1. The port must not accept traffic before the API can answer, or the
#      startup probe passes while uvicorn is still booting and the first
#      requests 502.
#   2. A database problem must not stop the port from opening. Cloud Run
#      reports a non-listening container as a bare "failed to start and listen
#      on PORT", which hides the real cause. Migrations are therefore bounded
#      and non-fatal by default: the revision comes up and /ready reports the
#      database as unavailable. Set MIGRATIONS_STRICT=true to fail the
#      revision instead.
set -eu

PORT="${PORT:-8080}"
API_PORT="${API_PORT:-8000}"
export PORT API_PORT

mkdir -p /tmp/nginx/body /tmp/nginx/proxy /tmp/nginx/fastcgi /tmp/nginx/uwsgi /tmp/nginx/scgi

envsubst '${PORT} ${API_PORT}' \
    < /etc/nginx/templates/accessgrid.conf.template \
    > /tmp/nginx/nginx.conf
nginx -t -c /tmp/nginx/nginx.conf

# ------------------------------------------------------------- diagnostics
# Printed before anything can fail, so the logs name the cause instead of
# leaving only Cloud Run's generic PORT error.
if [ -z "${DATABASE_URL:-}" ]; then
    echo "accessgrid: WARNING DATABASE_URL is not set; falling back to the development default (localhost:5432), which does not exist on Cloud Run" >&2
fi
case "${DATABASE_URL:-}" in
    *"/cloudsql/"*)
        socket_dir=$(printf '%s' "${DATABASE_URL}" | sed -n 's/.*host=\(\/cloudsql\/[^&]*\).*/\1/p')
        if [ -n "$socket_dir" ] && [ ! -d "$socket_dir" ]; then
            echo "accessgrid: WARNING $socket_dir does not exist; add the Cloud SQL connection to this service (Containers -> Connections)" >&2
        fi
        ;;
esac
python - <<'PY' || echo "accessgrid: WARNING settings could not be loaded; see the traceback above" >&2
from app.core.config import get_settings

settings = get_settings()
print(
    f"accessgrid: environment={settings.environment} ai_mode={settings.ai_mode} "
    f"storage={settings.storage_backend} dispatch={settings.task_dispatch} "
    f"redis_enabled={settings.redis_enabled}",
    flush=True,
)
print(f"accessgrid: database={settings.dsn_without_password()}", flush=True)
PY

# --------------------------------------------------------------- migrations
if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
    echo "accessgrid: alembic upgrade head"
    if timeout "${MIGRATION_TIMEOUT:-120}" alembic upgrade head; then
        echo "accessgrid: migrations applied"
    else
        status=$?
        echo "accessgrid: alembic upgrade head failed (exit ${status})" >&2
        if [ "${MIGRATIONS_STRICT:-false}" = "true" ]; then
            exit "$status"
        fi
        echo "accessgrid: starting anyway; /ready will report the database as unavailable" >&2
    fi
fi

echo "accessgrid: starting uvicorn on 127.0.0.1:${API_PORT}"
uvicorn app.main:app \
    --host 127.0.0.1 \
    --port "${API_PORT}" \
    --proxy-headers \
    --forwarded-allow-ips='*' &
API_PID=$!

waited=0
until python -c "
import socket, sys
s = socket.socket()
s.settimeout(1)
sys.exit(0 if s.connect_ex(('127.0.0.1', ${API_PORT})) == 0 else 1)
" 2>/dev/null; do
    if ! kill -0 "$API_PID" 2>/dev/null; then
        echo "accessgrid: uvicorn exited during startup" >&2
        wait "$API_PID" || exit $?
        exit 1
    fi
    waited=$((waited + 1))
    if [ "$waited" -ge "${API_START_TIMEOUT:-60}" ]; then
        echo "accessgrid: uvicorn did not open ${API_PORT} within ${API_START_TIMEOUT:-60}s" >&2
        exit 1
    fi
    sleep 1
done

echo "accessgrid: API is up; starting nginx on :${PORT}"
# nginx becomes pid 1 and receives Cloud Run's SIGTERM; uvicorn is torn down
# with the instance.
exec nginx -c /tmp/nginx/nginx.conf -g 'daemon off;'
