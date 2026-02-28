# C2 Cutover Map — Stable vs Replace

## Stable (keep; only extend)
- `contracts/base.py` — ContractModel/ContractMeta kernel
- `contracts/codec.py` — parse/pack/safe_parse monopoly (CI-enforced)
- `contracts/errors.py` — Err/Kind/Blame
- `contracts/upcast.py` — upcast registry
- `contracts/tool_lookup.py` — lookup I/O contracts
- `contracts/agent.py` — RunInput/RunOutput
- `infra/db/engine.py` — make_engine/make_session_factory
- `infra/settings.py` — Settings (extend with DBOS fields, not replace)
- `infra/model/pydantic_ai_gateway.py` — PydanticAIModelGateway + preflight
- `runtime/steps/normalize.py` — normalize_input (pure)
- `runtime/steps/finalize.py` — finalize_output (pure)
- `runtime/ports/model.py` — ModelGateway protocol
- `runtime/cli.py` — CLI (extend for C2D replay ops)
- `tests/unit/test_import_layers.py` — import DAG gate (hard keeper)
- `tests/unit/contracts/test_codec.py` — codec AST gate (hard keeper)

## Replace / Rewrite (C2B → C2C)
- `api/routes/runs.py:post_runs` — will call DBOS workflow in C2C
- `runtime/usecases/execute_run.py` — replaced by DBOS workflow in C2C; adapted for C2B schema
- `runtime/usecases/stream_events.py:gen_events` — replaced by event-table reader in C2D
- `runtime/events/projector.py` — **DELETED** in C2B; events appended, not projected
- `infra/repos/event_repo.py` — rewritten to read event table (not project)
- `infra/repos/run_repo.py` — rewritten for C2 schema
- `infra/repos/step_repo.py` — rewritten for C2 schema
- `infra/repos/blob_repo.py` — **DELETED** in C2B; replaced by artifact_repo
- `infra/repos/tool_repo.py` — **DELETED** in C2B; tool calls go into artifact table
- `infra/db/models.py` — reset to C2 ORM rows
- `runtime/ports/store.py` — updated protocols for C2 schema
- `tests/unit/runtime/test_agent_retry.py` — wrong retry doctrine; delete in C2C
- `tests/e2e/test_golden_trace.py` — projector-based; rewritten in C2B

## Override Decisions
- C1 inline `execute_run` survives C2B (adapted); DBOS replaces it in C2C
- `ToolCallStore`/`BlobStore` protocols removed; `ArtifactStore` + `IoFreezeStore` replace them
- `EventStore` flips from projection to direct append+read
- Retry doctrine: DBOS step retry only; provider/client retries = 0 (enforced in C2C)
- `run_id` = caller-supplied idempotency key from C2C onward; C2B repos accept explicit run_id
