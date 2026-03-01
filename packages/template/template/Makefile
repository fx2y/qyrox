bootstrap:
	uv sync --frozen

fmt:
	uv run ruff format .

lint:
	uv run ruff check .

type:
	uv run pyright

test:
	uv run pytest

dev:
	uv run agentkit dev

.PHONY: bootstrap fmt lint type test dev
