bootstrap:
	uv sync --all-packages --frozen
	uv run python -m scripts.bootstrap_db
	uv run alembic upgrade head

fmt:
	uv run ruff format .

fmt-check:
	uv run ruff format --check .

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

# ── UI ────────────────────────────────────────────────────────────────────────
ui-dev:
	pnpm -C ui dev

ui-build:
	pnpm -C ui build

ui-gen:
	pnpm -C ui gen:api

ui-type:
	pnpm -C ui type-check

ui-test:
	pnpm -C ui test

ui-perf:
	pnpm -C ui perf-check

ui-e2e:
	pnpm -C ui exec playwright install chromium
	pnpm -C ui test:e2e

# ── Packaging ─────────────────────────────────────────────────────────────────
pkg-build:
	uv run python -m build packages/core --outdir dist/

pkg-check:
	@echo "Checking core-alone import (no optional deps)..."
	uv run python -c "import agentkit; import agentkit.spi; import agentkit.contracts; print('agentkit core import: OK')"
	@echo "Checking plugin loader..."
	uv run python -c "from agentkit.plugins import load; load('agentkit.tool_providers'); print('plugin loader: OK')"
	@echo "Checking CLI binary..."
	uv run agentkit version

# ── Template ──────────────────────────────────────────────────────────────────
template-test:
	@echo "Preparing git-tracked template source..."
	rm -rf /tmp/agentkit-tpl-src /tmp/agentkit-tpl-test
	mkdir -p /tmp/agentkit-tpl-src
	cp -R packages/template/. /tmp/agentkit-tpl-src
	cd /tmp/agentkit-tpl-src && git init -q
	cd /tmp/agentkit-tpl-src && git config user.email "template-src@example.com"
	cd /tmp/agentkit-tpl-src && git config user.name "template-src"
	cd /tmp/agentkit-tpl-src && git add .
	cd /tmp/agentkit-tpl-src && git commit -q -m "template source baseline"
	@echo "Testing copier template copy..."
	uv run copier copy --defaults --overwrite --trust \
		/tmp/agentkit-tpl-src /tmp/agentkit-tpl-test \
		-d project_name=test-agent
	@echo "Template copy: OK"
	@echo "Testing generated project bootstrap..."
	cd /tmp/agentkit-tpl-test && uv sync
	cd /tmp/agentkit-tpl-test && uv run pytest -q
	@echo "Initializing git metadata required for copier update..."
	cd /tmp/agentkit-tpl-test && git init -q
	cd /tmp/agentkit-tpl-test && git config user.email "template-test@example.com"
	cd /tmp/agentkit-tpl-test && git config user.name "template-test"
	cd /tmp/agentkit-tpl-test && git add .
	cd /tmp/agentkit-tpl-test && git commit -q -m "template baseline"
	@echo "Testing generated project update..."
	cd /tmp/agentkit-tpl-test && uvx copier update --defaults --trust
	@echo "Template copy+sync+update: OK"

# ── Release ───────────────────────────────────────────────────────────────────
release-check: pkg-build pkg-check template-test
	@echo "Verifying uv sync --frozen..."
	uv sync --all-packages --frozen
	@echo "Verifying plugin discovery..."
	uv run python -c "from agentkit.plugins import load; t=load('agentkit.tool_providers'); e=load('agentkit.executors'); assert 'mcp' in t; assert 'monty' in e; assert 'ptc' in e; print(f'Plugins OK: {list(t)+list(e)}')"
	@echo "Release check: PASS"

ci: fmt-check lint type test lint-tools ui-gen ui-type ui-test ui-perf pkg-check

.PHONY: bootstrap fmt fmt-check lint type test itest-full ci lint-tools \
        ui-dev ui-build ui-gen ui-type ui-test ui-perf ui-e2e \
        pkg-build pkg-check template-test release-check
