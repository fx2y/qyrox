#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

export PYTHONPATH="${PYTHONPATH:-$ROOT_DIR}"
export DATABASE_URL="${DATABASE_URL:-postgresql+asyncpg://postgres:postgres@localhost:5432/agent}"
export DBOS_SYSTEM_DATABASE_URL="${DBOS_SYSTEM_DATABASE_URL:-postgresql://postgres:postgres@localhost:5432/dbos_sys}"

# Kill-harness should run in this profile.
export RUN_DBOS_KILL_HARNESS=1

# Model profile:
# - respect (default): keep caller/provider preference from env/.env
# - fast_fail: force local test model to avoid external provider latency/network
INTEGRATION_MODEL_MODE="${INTEGRATION_MODEL_MODE:-respect}"
if [[ "$INTEGRATION_MODEL_MODE" == "fast_fail" ]]; then
  export MODEL_ID="test"
  unset OPENAI_API_KEY || true
  unset DEEPSEEK_API_KEY || true
fi

exec uv run pytest -q tests/integration -rs "$@"
