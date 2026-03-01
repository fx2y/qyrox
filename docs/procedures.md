# Procedures

## Contract version bump

Trigger: any model field added, renamed, removed, or type-changed.

1. Copy the changed model -> `ModelNameV{N+1}` (keep old as `ModelNameV{N}` for upcasters)
2. Write `register_upcast(CONTRACT_ID, from_v=N, to_v=N+1, fn=...)` in `contracts/upcast.py`
3. Add fixture: `tests/fixtures/{contract_id}_v{N}.json` -> `v{N+1}.json` to verify upcast
4. Bump `ContractMeta.v` to `N+1` everywhere the model is constructed
5. Update `tests/snapshots/openapi.json` via:
   ```sh
   uv run python -c "
   import json; from fastapi.testclient import TestClient; from api.main import create_app
   app=create_app(); c=TestClient(app).__enter__()
   open('tests/snapshots/openapi.json','w').write(json.dumps(c.get('/openapi.json').json(),indent=2))
   "
   make ci
   ```

## Add endpoint (fast path)

1. Define request/response models in `contracts/` (ContractModel, frozen, extra=forbid)
2. Add core fn in `runtime/usecases/` (depends on ports only; no infra imports)
3. Add route in `api/routes/` calling the core fn via Depends()
4. Register router in `api/main.py`
5. Add unit + integration tests; update OpenAPI snapshot; run `make ci`

## Run `make ci` before every commit

Order: `ruff format` -> `ruff check` -> `pyright` -> `pytest`. All must be green.
Pre-commit hook enforces this automatically (see `.pre-commit-config.yaml`).

## Publish agentkit-core package

1. Bump `version` in `packages/core/pyproject.toml`
2. Run `make release-check` (build + extras + template smoke)
3. `uv run python -m build packages/core --outdir dist/`
4. `uv run twine upload dist/agentkit_core-{version}*`
5. Tag: `git tag v{version} && git push --tags`

## Add a new agentkit plugin package

1. Create `packages/providers/agentkit-{name}/` with `pyproject.toml` and wrapper class
2. Implement one of: `agentkit.spi.ToolProvider`, `Executor`, `Store`, or `TraceExporter`
3. Register entry point in `[project.entry-points."agentkit.{group}"]`
4. Add `[tool.uv.sources] agentkit-core = { workspace = true }` for local dev
5. Add to `[tool.uv.workspace] members` in root `pyproject.toml`
6. Run `uv sync --all-packages` then `make pkg-check` to verify discovery

## agentkit API stability rules

- Import only from `agentkit.contracts`, `agentkit.spi`, `agentkit.plugins` (stable)
- Never import from `contracts.*`, `runtime.*`, `infra.*`, `api.*` (internal)
- New plugin? Use `agentkit.plugins.load(group)` — no manual entry point parsing
- Extending SPI? Add method with default → backward compatible; removing requires major bump
- Experimental code goes in `agentkit.experimental.*` with no stability guarantee
