#!/bin/sh
# Container entrypoint for the single-service Cloud Run deployment.
#
#   nginx  :$PORT   -> static SPA, /api/* and /health proxied to uvicorn
#   uvicorn :$API_PORT (loopback only)
#
# Order matters on Cloud Run: the port must not accept traffic before the API
# can answer, otherwise the startup probe passes and the first requests 502.
set -eu

PORT="${PORT:-8080}"
API_PORT="${API_PORT:-8000}"
export PORT API_PORT

mkdir -p /tmp/nginx/body /tmp/nginx/proxy /tmp/nginx/fastcgi /tmp/nginx/uwsgi /tmp/nginx/scgi

envsubst '${PORT} ${API_PORT}' \
    < /etc/nginx/templates/accessgrid.conf.template \
    > /tmp/nginx/nginx.conf
nginx -t -c /tmp/nginx/nginx.conf

if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
    echo "accessgrid: alembic upgrade head"
    alembic upgrade head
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
    if [ "$waited" -ge "${API_START_TIMEOUT:-90}" ]; then
        echo "accessgrid: uvicorn did not open ${API_PORT} within ${API_START_TIMEOUT:-90}s" >&2
        exit 1
    fi
    sleep 1
done

echo "accessgrid: API is up; starting nginx on :${PORT}"
# nginx becomes pid 1 and receives Cloud Run's SIGTERM; uvicorn is torn down
# with the instance.
exec nginx -c /tmp/nginx/nginx.conf -g 'daemon off;'
