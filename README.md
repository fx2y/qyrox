# qyrox

Typed durable agent runtime library (`agentkit-core`) and reference FastAPI/DBOS/Postgres service with AST-enforced layered boundaries, append-only event ledgers, SSE stream resumption, and deterministic replay.

## Architecture

### AST-enforced layer DAG

```text
contracts/          Pure versioned Pydantic contracts (imports nothing internal)
  ^
  |-- runtime/      Usecases, execution engine, budgets, replay, CLI (imports contracts only)
  |     ^
  |     |-- infra/  Postgres repos, DBOS workflows, model gateway, MCP/Monty/PTC adapters
  |     |     ^
  |     |     |-- api/  FastAPI routes, SSE streaming, dependency wiring
  |     |
  |     +-- packages/core (agentkit-core)  Public library facade + plugin SPI (contracts + runtime only)
```

Cross-layer import boundaries are enforced in CI by AST inspection (`tests/unit/test_import_layers.py`).

### Core design

- **Durable execution (DBOS)**: `POST /runs` keys each DBOS workflow by `run_id` for idempotent submission. Mid-step process crashes resume from the last committed step without duplicate side effects (`ON CONFLICT DO NOTHING` on composite keys). Retries live at the workflow boundary (`_MAX_RETRIES=0` in the model gateway).
- **Append-only Postgres ledger**: Runs, steps, artifacts, `io_freeze` records, and events are persisted in PostgreSQL via SQLAlchemy async + Alembic migrations. Events are append-only with monotonic per-run `seq` allocated inside each step transaction—never projected retroactively.
- **SSE resumption**: `GET /runs/{run_id}/events` streams Server-Sent Events and resumes cleanly from any offset via the integer `Last-Event-ID` header (`fetch_events_after(after_seq)`).
- **Deterministic replay and fork**: Completed or partial runs can be replayed from any step in `live` or `freeze` mode (reusing frozen external I/O records) or forked into a new `run_id`.
- **Contracts discipline**: All inter-layer payloads inherit from `ContractModel` (`frozen=True, extra="forbid"`). Persisted JSONB columns are wrapped in `StoredEnvelope {schema_id, schema_v, body}`, with `contracts/codec.py` as the sole serialization boundary.
- **Plugin workspace (`packages/`)**: `agentkit-core` exposes the stable public API and entry-point SPI (`agentkit.tool_providers`, `agentkit.executors`), backed by modular provider packages (`agentkit-mcp`, `agentkit-monty`, `agentkit-ptc`) and a Copier project scaffold (`packages/template`).

## Quickstart

### Prerequisites

- Python 3.12+ and [`uv`](https://docs.astral.sh/uv/)
- Docker (for PostgreSQL 16)
- Node.js 22+ and `pnpm` (optional, for the Next.js workbench in `ui/`)

### Run locally

```bash
cp .env.example .env
docker compose up -d          # Postgres (app DB + DBOS system DB)
make bootstrap                # uv sync --all-packages + DB provisioning + alembic upgrade head
uv run uvicorn api.main:app --reload --port 8000
```

Required environment variables in `.env`:

- `DATABASE_URL` — `postgresql+asyncpg://...` URL for the application pool
- `DBOS_SYSTEM_DATABASE_URL` — `postgresql://...` (psycopg sync URL, no `+asyncpg`) for the DBOS system DB
- `MODEL_ID` and provider key (`OPENAI_API_KEY` or `DEEPSEEK_API_KEY`)

If port `5432` is already bound locally, `scripts/env.local.sh` selects a fallback host port unless `QYROX_AUTO_POSTGRES_PORT=0`.

### Sample workflow

```bash
# Execute a durable run (returns DONE | ERR)
curl -s -X POST http://localhost:8000/runs \
  -H 'Content-Type: application/json' \
  -d '{"user_text": "What is the capital of France?"}' | jq .

# Inspect run state and steps
curl -s http://localhost:8000/runs/<run_id> | jq .

# Stream events with optional Last-Event-ID resume
curl -s http://localhost:8000/runs/<run_id>/events

# CLI equivalents
uv run python -m runtime.cli run --text "What is the capital of France?"
uv run python -m runtime.cli tail --run-id <run_id>
uv run python -m runtime.cli get --run-id <run_id>
uv run python -m runtime.cli replay --run-id <run_id> --from-step 1 --mode freeze
uv run python -m runtime.cli fork --source-run-id <run_id> --from-step 1
```

## Development gates

```bash
make ci            # ruff format/lint, pyright, pytest, tool lint, UI checks, pkg-check
make fmt           # ruff format
make lint          # ruff check
make type          # pyright
make test          # pytest
make itest-full    # full integration suite including DBOS crash-resume harness
make release-check # build wheel/sdist, verify isolated imports, smoke-test copier template
```

`itest-full` supports `INTEGRATION_MODEL_MODE=respect` (default, uses `.env` provider) and `INTEGRATION_MODEL_MODE=fast_fail` (forces local `MODEL_ID=test`).

## Repository layout

```text
contracts/          Frozen Pydantic contracts, StoredEnvelope, codec, upcasters
runtime/            Use cases, execution runner, budget/freeze/plan, event projector, CLI
infra/              SQLAlchemy/Postgres repos, DBOS workflows/steps, model gateway, MCP/Monty/PTC
api/                FastAPI application, route handlers, SSE event stream
alembic/            PostgreSQL schema migrations
packages/
  core/             agentkit-core public package and plugin SPI
  providers/        agentkit-mcp, agentkit-monty, agentkit-ptc entry-point plugins
  template/         Copier template for downstream agent projects
ui/                 Next.js + React Query + Orval run inspector workbench
tests/              Unit (including AST layer checks), integration, RLM, perf, and E2E suites
docs/               Architecture decision records and operational procedures
```

## License

Apache License 2.0. See [LICENSE](LICENSE).
