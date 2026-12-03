#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

if ! docker compose ps --status running --services | grep -qx backend; then
  echo "Compose stack is not running. Start it with ./scripts/dev.sh first." >&2
  exit 1
fi

docker compose exec backend python -m app.seed
