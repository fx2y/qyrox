# ADR 001: Immutable Agent Ledger and Strict Topology

## Context
The runtime must survive crashes, replay deterministically, and keep boundaries auditable. C2 made DBOS the durability engine and C3 added MCP tool-plane controls. This ADR records the non-negotiable design surface.

## Decisions

### D1: Strict Layer DAG
Dependency flow is fixed: `api -> infra -> runtime -> contracts`.
- `contracts/`: versioned immutable envelopes and DTOs.
- `runtime/`: usecases/ports/policies, no vendor SDK types.
- `infra/`: SQLAlchemy, DBOS, pydantic-ai, MCP adapters.
- `api/`: FastAPI routes/deps only.

Enforcement: AST import-layer tests fail CI on violations.

### D2: Contract Immutability and Codec Monopoly
All boundary models inherit `ContractModel(frozen=True, extra=forbid)`.
Only `contracts/codec.py` can call `model_validate`/`model_dump`.
Stored JSON payloads use `StoredEnvelope{schema_id,schema_v,body}`.

### D3: Canonical C2 Ledger (No C1 Projection Doctrine)
Source of truth is append-style tables:
- `run(run_id,status,created_at,input)`
- `step(run_id,step_idx,kind,input,output,started_at,ended_at)`
- `io_freeze(run_id,step_idx,call_key,output)`
- `event(run_id,seq,ev)`
- `artifact(artifact_id,run_id,blob_uri,meta)`

Rules:
- `event` is append-only.
- `run.status` is the only mutable business field.
- `seq` is allocated in-step from DB (`MAX(seq)+1`), never workflow-memory counters.

### D4: DBOS as Engine of Record
One run = one DBOS workflow id (`run_id`).
Submit path uses `SetWorkflowID(run_id)` for idempotent start.
Startup order is strict: `register_workflows()` -> `DBOS(config,fastapi=app)` -> lifespan engine/init ctx -> `DBOS.launch()`.
Misconfig is fail-fast at app creation (no silent downgrade).

### D5: Replay/Fork and Streaming
Replay/fork are operator surfaces under `/admin/runs/*`.
Replay accepts `mode=live|freeze`; freeze requires io_freeze coverage for replayed model steps.
SSE streams from `event` table with seq resume (`Last-Event-ID`).
Transport emits typed `stream.err` envelopes; generator exits on client disconnect.

### D6: Tool Plane Doctrine
Tool exposure is bounded through route->allowlist->budget (`select_tools` seam).
MCP call persistence uses typed `McpCallRecord` + artifact rows.
Default execution remains sequential until ordered-parallel proof exists.

## Implications
- DB failures fail closed (HTTP 500 + rollback expectations).
- Env/config faults fail fast or 503 at dependency preflight.
- Crash-resume safety depends on idempotent step writes (`ON CONFLICT DO NOTHING`) plus deterministic event dedupe.
- Any new operator/debug surface must read canonical tables, not reconstruct facts from ad-hoc projections.
