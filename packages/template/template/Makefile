bootstrap:
	uv sync

fmt:
	uv run ruff format .

lint:
	uv run ruff check .

type:
	uv run pyright

test:
	uv run pytest

dev:
	uv run uvicorn api.main:app --reload

.PHONY: bootstrap fmt lint type test dev
