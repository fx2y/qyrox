# qyrox — typed agent runtime

## Golden path

```sh
cp .env.example .env
docker compose up -d          # postgres (app DB + DBOS system DB)
make bootstrap                 # uv sync + schema migrations
uv run uvicorn api.main:app --reload --port 8000
```

If `5432` is already taken locally, `scripts/env.local.sh` auto-selects a safe fallback host port unless `QYROX_AUTO_POSTGRES_PORT=0`.

`.env` required vars:
- `DATABASE_URL` – asyncpg URL for app pool (e.g. `postgresql+asyncpg://postgres:postgres@localhost/agent`)
- `DBOS_SYSTEM_DATABASE_URL` – plain psycopg URL for DBOS internal pool (no `+asyncpg`)
- `MODEL_ID` / `OPENAI_API_KEY` or `DEEPSEEK_API_KEY` for your chosen provider

### Sample run

```sh
# POST a run (synchronous; DBOS workflow; returns DONE|ERR)
curl -s -X POST http://localhost:8000/runs \
  -H 'Content-Type: application/json' \
  -d '{"user_text": "What is the capital of France?"}' | jq .

# Fetch run + steps
curl -s http://localhost:8000/runs/<run_id> | jq .

# Stream events (SSE; seq-based resume via Last-Event-ID)
curl -s http://localhost:8000/runs/<run_id>/events

# CLI (httpx-based; errors → stderr; JSONL → stdout)
python -m runtime.cli run --text "What is the capital of France?"
python -m runtime.cli tail --run-id <run_id>
python -m runtime.cli get  --run-id <run_id>
python -m runtime.cli replay --run-id <run_id> --from-step 1 --mode live
python -m runtime.cli replay --run-id <run_id> --from-step 1 --mode freeze
python -m runtime.cli fork   --source-run-id <run_id> --from-step 1
```

## Dev gates

```sh
make bootstrap # sync deps + provision DBs + run migrations
make ci        # fmt + lint + type + test
make itest-full # integration incl. DBOS kill-harness (respects MODEL_ID/provider env)
make fmt       # ruff format
make lint      # ruff check
make type      # pyright
make test      # pytest
```

`itest-full` model mode:
- default `INTEGRATION_MODEL_MODE=respect` (keeps your `.env` provider preference, e.g. DeepSeek)
- optional `INTEGRATION_MODEL_MODE=fast_fail` (forces local `MODEL_ID=test` to avoid external model latency)

## Architecture

### Layer DAG
```
contracts/   – versioned Pydantic contracts (pure; no external deps)
runtime/     – usecases / execution / CLI (imports contracts only)
infra/       – DB repos, model gateway, MCP adapters (imports runtime + contracts)
api/         – FastAPI routes/deps (imports infra + runtime + contracts)
```
Violations fail CI AST-walk (`tests/unit/test_import_layers.py`).

### Durability engine (DBOS)
- `POST /runs` is idempotent: same `run_id` reuses the existing workflow checkpoint.
- `run_id` is the DBOS workflow ID. Caller may supply it; route generates `uuid4()` if absent.
- Kill -9 mid-step → DBOS resumes from last completed step on restart. No duplicate side effects (DB inserts use `ON CONFLICT DO NOTHING`).
- Step args/returns: JSON primitives only. Steps create their own sessions via `infra.dbos._ctx`.
- Single retry layer: `_MAX_RETRIES=0` in gateway; DBOS workflow retry handles provider failures.
- Startup order: `register_workflows()` → `DBOS(config, fastapi=app)` → `lifespan: engine→_ctx.init()→DBOS.launch()`.

### Events
- Source of truth: append-only `event` table. Never projected from run/step rows.
- Seq = `MAX(seq)+1` queried inside each step transaction (monotonic, stable under replay).
- SSE resume: `Last-Event-ID` integer header → `fetch_events_after(after_seq)`.

### Parallel policy
Serial tool execution by default (`sequential` mode in `infra/dbos/agents.py`).
Parallel mode requires a golden suite proving ordered-event equivalence first.

### Contracts discipline
- `ContractModel`: `frozen=True, extra=forbid`. All inter-layer facts use versioned contracts.
- `StoredEnvelope {schema_id, schema_v, body}` wraps all JSONB columns.
- `contracts/codec.py` is the only site for `model_dump`/`model_validate`. Enforced by CI AST check.

## Live tool

`lookup` is a live Wikimedia/Wikipedia search adapter. Results are stored as `tool_call` artifact rows.
In C3A+ the lookup core is also exposed as an internal FastMCP server.
