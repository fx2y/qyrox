# Bootstrap Guide

## Prerequisites
- Docker + Docker Compose (for postgres) or external PostgreSQL 13+
- Python 3.12+
- `uv` (https://github.com/astral-sh/uv)

## Quick Start (5 min)

```bash
# 1. Create local env file
cp .env.example .env

# 2. Start PostgreSQL (or ensure remote is running)
docker compose up -d

# 3. Install deps + create DB if missing + apply migrations
make bootstrap

# 4. Start API server (reload mode for development)
uv run uvicorn api.main:app --reload --port 8000
```

`.env` is loaded automatically by bootstrap, Alembic, and app startup. If `5432` is occupied, change both `POSTGRES_PORT` and `DATABASE_URL` in `.env`; `make bootstrap` will follow the remapped port without manual env export.

If you are using DeepSeek instead of OpenAI, set:
```bash
MODEL_ID=deepseek:deepseek-chat
DEEPSEEK_API_KEY=...
```

## Verify Everything Works

```bash
# Health check
curl http://localhost:8000/healthz

# Create a run (requires the matching provider key in env or .env)
curl -X POST http://localhost:8000/runs \
  -H 'Content-Type: application/json' \
  -d '{"user_text": "What is the capital of France?"}'

# Or use CLI; transport/config failures print concise operator errors to stderr
python -m runtime.cli run --text "What is the capital of France?"

# Or use tests (no external API needed)
make test
```

## Run All Checks

```bash
# Format + lint + type + test (all must be green)
make ci

# Individual checks
make fmt      # auto-format code
make lint     # ruff check
make type     # pyright
make test     # pytest (64 tests)
```

## Environment Variables

`.env` file (auto-created; edit as needed):
```
POSTGRES_PORT=5432
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/agent
# MODEL_ID=openai:gpt-4-turbo  # optional; defaults to gpt-4.1-mini
# OPENAI_API_KEY=sk-...        # required only if using real model
# MODEL_ID=deepseek:deepseek-chat
# DEEPSEEK_API_KEY=...         # use this instead if running DeepSeek
```

## Without External LLM (for development/testing)

All tests use `FakeModelGateway` and do NOT require API keys:
```bash
uv run pytest               # full test suite, no external model calls
uv run pytest tests/unit   # unit tests only
```

## Database Reset

```bash
# Drop and recreate (WARNING: loses data)
docker compose down -v
docker compose up -d
uv run alembic upgrade head
```

## Troubleshooting

**"psycopg" connection error:**
- Ensure postgres is running: `docker compose ps`
- If `5432` is occupied, set `POSTGRES_PORT=<free_port>` in `.env` and update `DATABASE_URL` to the same host port
- Check DATABASE_URL in .env matches actual postgres

**"module not found" errors:**
- Run `uv sync --frozen` again
- Check `uv.lock` is committed

**Tests hang or fail:**
- Ensure postgres is responsive: `psql postgresql://postgres:postgres@localhost:5432/agent`
- Check all migrations applied: `uv run alembic current`
