# Ship Matrix 04

| Step | Status | Command | Log |
|---|---|---|---|
| `tr01-01` | **PASS** | `docker compose up -d` | `dist/evidence/signoff/tr01-01.log` |
| `tr01-02` | **PASS** | `make bootstrap` | `dist/evidence/signoff/tr01-02.log` |
| `tr01-03` | **PASS** | `uv run python -c "from infra.settings import get_settings; from infra.dbos.config import build_dbos_config; build_dbos_config(get_settings()); print('dbos_config_ok')"` | `dist/evidence/signoff/tr01-03.log` |
| `tr02-01` | **PASS** | `uv run uvicorn api.main:app --port 8000` | `dist/evidence/signoff/api.log` |
| `tr02-02` | **PASS** | `curl -fsS http://localhost:8000/openapi.json | jq -e '.paths|keys|length==11'` | `dist/evidence/signoff/tr02-02.log` |
| `tr03-01` | **PASS** | `curl -fsS -X POST http://localhost:8000/runs -H 'Content-Type: application/json' -d '{"run_id":"2cb8ad1d-fa3f-4dc2-990c-b653d8da0fe8","user_text":"Explain replay safety in one paragraph."}' | tee /home/haris/projects/qyrox/dist/evidence/signoff/tr03-01.body.json | jq -e '.run_id=="2cb8ad1d-fa3f-4dc2-990c-b653d8da0fe8" and (.status=="DONE" or .status=="ERR")'` | `dist/evidence/signoff/tr03-01.log` |
| `tr03-02` | **PASS** | `curl -fsS -X POST http://localhost:8000/admin/runs/2cb8ad1d-fa3f-4dc2-990c-b653d8da0fe8/replay -H 'Content-Type: application/json' -d '{"run_id":"2cb8ad1d-fa3f-4dc2-990c-b653d8da0fe8","from_step_idx":0,"mode":"live"}' | jq -e '.run_id=="2cb8ad1d-fa3f-4dc2-990c-b653d8da0fe8"'` | `dist/evidence/signoff/tr03-02.log` |
| `tr03-03` | **PASS** | `curl -fsS -X POST http://localhost:8000/admin/runs/fork -H 'Content-Type: application/json' -d '{"source_run_id":"2cb8ad1d-fa3f-4dc2-990c-b653d8da0fe8","from_step_idx":0}' | jq -e '.run_id|length>0'` | `dist/evidence/signoff/tr03-03.log` |
| `tr05-01` | **PASS** | `docker compose exec -T db psql -U postgres -d agent -c "SELECT run_id,status FROM run ORDER BY created_at DESC LIMIT 5;"` | `dist/evidence/signoff/tr05-01.log` |
| `tr05-02` | **PASS** | `test "$(docker compose exec -T db psql -U postgres -d agent -tAc "SELECT count(*) FROM (SELECT 1 FROM step GROUP BY run_id,step_idx HAVING COUNT(*)>1) q;")" = "0"` | `dist/evidence/signoff/tr05-02.log` |
| `tr05-03` | **PASS** | `test "$(docker compose exec -T db psql -U postgres -d agent -tAc "SELECT count(*) FROM (SELECT 1 FROM event GROUP BY run_id HAVING COUNT(*)<>COUNT(DISTINCT seq)) q;")" = "0"` | `dist/evidence/signoff/tr05-03.log` |
| `tr06-01` | **PASS** | `uv run python -m scripts.prove_code_exec_sql | tee /home/haris/projects/qyrox/dist/evidence/signoff/tr06-01.body.txt` | `dist/evidence/signoff/tr06-01.log` |
| `tr08-01` | **PASS** | `uv run pytest -q tests/unit/contracts/test_codec.py` | `dist/evidence/signoff/tr08-01.log` |
| `tr08-02` | **PASS** | `uv run pytest -q tests/unit/test_import_layers.py` | `dist/evidence/signoff/tr08-02.log` |
| `tr08-03` | **PASS** | `uv run pytest -q tests/unit/infra/test_dbos_agents.py` | `dist/evidence/signoff/tr08-03.log` |
| `tr10-01` | **PASS** | `make pkg-check` | `dist/evidence/signoff/tr10-01.log` |
| `tr11-01` | **PASS** | `make template-test` | `dist/evidence/signoff/tr11-01.log` |
| `tr12-01` | **PASS** | `pnpm -C ui gen:api` | `dist/evidence/signoff/tr12-01.log` |
| `tr12-02` | **PASS** | `pnpm -C ui exec playwright install chromium` | `dist/evidence/signoff/tr12-02.log` |
| `tr07-01` | **PASS** | `NEXT_PUBLIC_API_URL=http://localhost:8000 pnpm -C ui dev --port 3000` | `dist/evidence/signoff/ui.log` |
| `tr07-02` | **PASS** | `PLAYWRIGHT_BASE_URL=http://localhost:3000 pnpm -C ui test:e2e` | `dist/evidence/signoff/tr07-02.log` |
| `tr12-03` | **PASS** | `make ci` | `dist/evidence/signoff/tr12-03.log` |
| `tr13-01` | **PASS** | `sqlite3 spec-0/04-tasks.sqlite "select cycle,status,count(*) from tasklist group by cycle,status order by cycle,status;"` | `dist/evidence/signoff/tr13-01.log` |
