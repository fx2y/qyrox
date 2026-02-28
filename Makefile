bootstrap:
	uv sync --frozen
	uv run python -m scripts.bootstrap_db
	uv run alembic upgrade head

fmt:
	uv run ruff format .

lint:
	uv run ruff check .

type:
	uv run pyright

test:
	uv run pytest

ci: fmt lint type test

.PHONY: bootstrap fmt lint type test ci
