# qyrox — typed agent runtime

## Golden path

```sh
cp .env.example .env
docker compose up -d
make bootstrap
uv run uvicorn api.main:app --reload --port 8000
```

`.env` is loaded by bootstrap, Alembic, and the app process, so host-port remaps and provider keys do not require manual shell export.

If you have a DeepSeek key instead of an OpenAI key, set `MODEL_ID=deepseek:deepseek-chat` and `DEEPSEEK_API_KEY=...` in `.env`.

### Sample run

```sh
# POST a run (synchronous; returns DONE|ERR)
# Requires the provider key for your chosen MODEL_ID.
# OpenAI default: OPENAI_API_KEY=...
# DeepSeek: MODEL_ID=deepseek:deepseek-chat and DEEPSEEK_API_KEY=...
curl -s -X POST http://localhost:8000/runs \
  -H 'Content-Type: application/json' \
  -d '{"user_text": "What is the capital of France?"}' | jq .

# Fetch run status
curl -s http://localhost:8000/runs/<run_id> | jq .

# Stream events (SSE)
curl -s http://localhost:8000/runs/<run_id>/events

# CLI
python -m runtime.cli run --text "What is the capital of France?"   # prints JSONL event stream
python -m runtime.cli tail --run-id <run_id>                        # tails /runs/{id}/events as JSONL
python -m runtime.cli replay --fixture tests/fixtures/run_golden.jsonl
```

## Dev gates

```sh
make bootstrap # sync deps + ensure DB exists + run migrations
make ci        # fmt + lint + type + test
make fmt       # ruff format
make lint      # ruff check
make type      # pyright
make test      # pytest
```

## Package layout

```
contracts/   – versioned Pydantic contracts (pure; no deps)
runtime/     – core logic / use-cases / CLI (imports contracts only)
infra/       – DB adapters, model gateway, tools (imports runtime + contracts)
api/         – FastAPI routes/deps (imports infra + runtime + contracts)
tests/       – unit / integration / e2e / fixtures / snapshots
alembic/     – DB migrations
```

## Live tool

`lookup` is now a live Wikimedia/Wikipedia search adapter. Tool rows persist the real query and returned hit list rather than synthetic placeholder text.
