# qyrox — typed agent runtime

## Golden path

```sh
uv sync
docker compose up -d
uv run alembic upgrade head
uv run uvicorn api.main:app --reload --port 8000
```

## Dev gates

```sh
make ci        # fmt + lint + type + test
make fmt       # ruff format
make lint      # ruff check
make type      # pyright
make test      # pytest
```

## Package layout

```
contracts/   – versioned Pydantic contracts (pure; no deps)
runtime/     – core logic / use-cases (imports contracts only)
infra/       – DB adapters, providers (imports runtime + contracts)
api/         – FastAPI routes/deps (imports infra + runtime + contracts)
tests/       – unit / integration / e2e / fixtures / snapshots
alembic/     – DB migrations
```
