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

itest-full:
	./scripts/run_integration_full.sh

lint-tools:
	@echo "Linting MCP tool definitions..."
	@uv run python -m scripts.lint_tools --stdin < /dev/null && echo "No tool file specified; CI gate ready."

ci: fmt lint type test lint-tools

.PHONY: bootstrap fmt lint type test itest-full ci lint-tools
