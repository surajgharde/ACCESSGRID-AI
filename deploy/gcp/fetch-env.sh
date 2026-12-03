#!/bin/bash
# Refresh /opt/accessgrid/.env from Secret Manager using the VM service account.
# Invoked by startup and by every deploy so secret rotations need no reboot.
set -euo pipefail
umask 077

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
. "$APP_DIR/deploy.env"

if [ -z "${PROJECT_ID:-}" ] || [ -z "${ENV_SECRET:-}" ]; then
  echo "PROJECT_ID and ENV_SECRET must be present in $APP_DIR/deploy.env" >&2
  exit 1
fi

TOKEN=""
for _ in $(seq 1 30); do
  TOKEN="$(curl -fsS \
    -H "Metadata-Flavor: Google" \
    "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token" \
    | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])' 2>/dev/null || true)"
  [ -n "$TOKEN" ] && break
  sleep 2
done
if [ -z "$TOKEN" ]; then
  echo "Could not obtain a VM metadata access token" >&2
  exit 1
fi

RESPONSE="$(mktemp)"
NEW_ENV="$APP_DIR/.env.new"
cleanup() {
  rm -f "$RESPONSE" "$NEW_ENV"
}
trap cleanup EXIT

curl -fsSL \
  -H "Authorization: Bearer $TOKEN" \
  "https://secretmanager.googleapis.com/v1/projects/$PROJECT_ID/secrets/$ENV_SECRET/versions/latest:access" \
  -o "$RESPONSE"

python3 - "$RESPONSE" > "$NEW_ENV" <<'PY'
import base64
import json
import sys

with open(sys.argv[1], "rb") as handle:
    payload = json.load(handle)
data = payload.get("payload", {}).get("data")
if not data:
    raise SystemExit("Secret Manager response did not contain payload.data")
text = base64.b64decode(data).decode("utf-8")
if "SECRET_KEY=" not in text or "DATABASE_URL=" not in text:
    raise SystemExit("Runtime secret is missing required keys")
sys.stdout.write(text)
PY

chmod 0600 "$NEW_ENV"
mv "$NEW_ENV" "$APP_DIR/.env"
echo "Refreshed runtime environment from Secret Manager ($ENV_SECRET)"
