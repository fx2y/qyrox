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
