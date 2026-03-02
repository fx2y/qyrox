#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

source "$ROOT_DIR/scripts/env.local.sh"

EVID_DIR="$ROOT_DIR/dist/evidence/signoff"
MATRIX_PATH="$ROOT_DIR/dist/ship-matrix-04.md"
API_LOG="$EVID_DIR/api.log"
UI_LOG="$EVID_DIR/ui.log"
API_PORT="${API_PORT:-8000}"
UI_PORT="${UI_PORT:-3000}"
PLAYWRIGHT_BASE_URL="${PLAYWRIGHT_BASE_URL:-http://localhost:${UI_PORT}}"

mkdir -p "$EVID_DIR"

cat >"$MATRIX_PATH" <<EOF
# Ship Matrix 04

| Step | Status | Command | Log |
|---|---|---|---|
EOF

API_PID=""
UI_PID=""

cleanup() {
  if [[ -n "$API_PID" ]] && kill -0 "$API_PID" >/dev/null 2>&1; then
    kill "$API_PID" >/dev/null 2>&1 || true
    wait "$API_PID" 2>/dev/null || true
  fi
  if [[ -n "$UI_PID" ]] && kill -0 "$UI_PID" >/dev/null 2>&1; then
    kill "$UI_PID" >/dev/null 2>&1 || true
    wait "$UI_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT

matrix_row() {
  local step="$1"
  local status="$2"
  local command="$3"
  local log_path="$4"
  printf '| `%s` | **%s** | `%s` | `%s` |\n' "$step" "$status" "$command" "$log_path" >>"$MATRIX_PATH"
}

run_step() {
  local step="$1"
  local command="$2"
  local log_path="$EVID_DIR/${step}.log"
  if bash -lc "$command" >"$log_path" 2>&1; then
    matrix_row "$step" "PASS" "$command" "dist/evidence/signoff/${step}.log"
  else
    matrix_row "$step" "FAIL" "$command" "dist/evidence/signoff/${step}.log"
    cat "$log_path" >&2
    exit 1
  fi
}

wait_http_ok() {
  local url="$1"
  local timeout="${2:-60}"
  local i=0
  until curl -fsS "$url" >/dev/null 2>&1; do
    i=$((i + 1))
    if [[ "$i" -ge "$timeout" ]]; then
      echo "timeout waiting for $url" >&2
      return 1
    fi
    sleep 1
  done
}

run_step "tr01-01" "docker compose up -d"
run_step "tr01-02" "make bootstrap"
run_step "tr01-03" "uv run python -c \"from infra.settings import get_settings; from infra.dbos.config import build_dbos_config; build_dbos_config(get_settings()); print('dbos_config_ok')\""

bash -lc "uv run uvicorn api.main:app --port ${API_PORT}" >"$API_LOG" 2>&1 &
API_PID="$!"
wait_http_ok "http://localhost:${API_PORT}/healthz"
matrix_row "tr02-01" "PASS" "uv run uvicorn api.main:app --port ${API_PORT}" "dist/evidence/signoff/api.log"

run_step "tr02-02" "curl -fsS http://localhost:${API_PORT}/openapi.json | jq -e '.paths|keys|length==11'"

RUN_ID="$(uv run python -c 'import uuid; print(uuid.uuid4())')"
run_step "tr03-01" "curl -fsS -X POST http://localhost:${API_PORT}/runs -H 'Content-Type: application/json' -d '{\"run_id\":\"${RUN_ID}\",\"user_text\":\"Explain replay safety in one paragraph.\"}' | tee ${EVID_DIR}/tr03-01.body.json | jq -e '.run_id==\"${RUN_ID}\" and (.status==\"DONE\" or .status==\"ERR\")'"
run_step "tr03-02" "curl -fsS -X POST http://localhost:${API_PORT}/admin/runs/${RUN_ID}/replay -H 'Content-Type: application/json' -d '{\"run_id\":\"${RUN_ID}\",\"from_step_idx\":0,\"mode\":\"live\"}' | jq -e '.run_id==\"${RUN_ID}\"'"
run_step "tr03-03" "curl -fsS -X POST http://localhost:${API_PORT}/admin/runs/fork -H 'Content-Type: application/json' -d '{\"source_run_id\":\"${RUN_ID}\",\"from_step_idx\":0}' | jq -e '.run_id|length>0'"

run_step "tr05-01" "docker compose exec -T db psql -U postgres -d agent -c \"SELECT run_id,status FROM run ORDER BY created_at DESC LIMIT 5;\""
run_step "tr05-02" "test \"\$(docker compose exec -T db psql -U postgres -d agent -tAc \"SELECT count(*) FROM (SELECT 1 FROM step GROUP BY run_id,step_idx HAVING COUNT(*)>1) q;\")\" = \"0\""
run_step "tr05-03" "test \"\$(docker compose exec -T db psql -U postgres -d agent -tAc \"SELECT count(*) FROM (SELECT 1 FROM event GROUP BY run_id HAVING COUNT(*)<>COUNT(DISTINCT seq)) q;\")\" = \"0\""

run_step "tr06-01" "uv run python -m scripts.prove_code_exec_sql | tee ${EVID_DIR}/tr06-01.body.txt"

run_step "tr08-01" "uv run pytest -q tests/unit/contracts/test_codec.py"
run_step "tr08-02" "uv run pytest -q tests/unit/test_import_layers.py"
run_step "tr08-03" "uv run pytest -q tests/unit/infra/test_dbos_agents.py"

run_step "tr10-01" "make pkg-check"
run_step "tr11-01" "make template-test"

run_step "tr12-01" "pnpm -C ui gen:api"
run_step "tr12-02" "pnpm -C ui exec playwright install chromium"

bash -lc "NEXT_PUBLIC_API_URL=http://localhost:${API_PORT} pnpm -C ui dev --port ${UI_PORT}" >"$UI_LOG" 2>&1 &
UI_PID="$!"
wait_http_ok "http://localhost:${UI_PORT}/runs"
matrix_row "tr07-01" "PASS" "NEXT_PUBLIC_API_URL=http://localhost:${API_PORT} pnpm -C ui dev --port ${UI_PORT}" "dist/evidence/signoff/ui.log"

run_step "tr07-02" "PLAYWRIGHT_BASE_URL=${PLAYWRIGHT_BASE_URL} pnpm -C ui test:e2e"

run_step "tr12-03" "make ci"

run_step "tr13-01" "sqlite3 spec-0/04-tasks.sqlite \"select cycle,status,count(*) from tasklist group by cycle,status order by cycle,status;\""

echo "Signoff complete. Matrix: $MATRIX_PATH"
