#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../backend"

export ENVIRONMENT=test
# Read dotenv as data, not shell code. Settings validates the isolated DB name.
export TEST_DATABASE_URL="$(.venv/bin/python - <<'PYTHON'
import os
from pathlib import Path
from dotenv import dotenv_values
values = {**dotenv_values(Path("../.env")), **dotenv_values(Path(".env"))}
print(os.environ.get("TEST_DATABASE_URL") or values.get("TEST_DATABASE_URL") or
      "postgresql+asyncpg://accessgrid:accessgrid@localhost:5432/accessgrid_test")
PYTHON
)"
export DATABASE_URL="$TEST_DATABASE_URL"
export AI_MODE=test
export STORAGE_BACKEND=memory
export TASK_DISPATCH=inline
export REDIS_ENABLED=false
export SECRET_KEY=test-secret-key-not-for-production
export COOKIE_SECURE=false

.venv/bin/alembic upgrade head
.venv/bin/pytest "$@"
