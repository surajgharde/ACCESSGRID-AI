#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

if [ ! -f .env ]; then
  echo "Missing .env. Copy .env.example and fill required development values." >&2
  exit 1
fi

docker compose build
docker compose up -d

echo "Waiting for backend health..."
for _ in $(seq 1 60); do
  if curl -fsS http://localhost:8000/health >/dev/null 2>&1; then
    echo "Backend is up: http://localhost:8000/docs"
    echo "Frontend: http://localhost:8080"
    echo "MinIO console: http://localhost:9001"
    exit 0
  fi
  sleep 2
done

echo "Backend did not become healthy. Run: docker compose logs backend" >&2
exit 1
