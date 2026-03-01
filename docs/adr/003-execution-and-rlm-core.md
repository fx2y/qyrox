# ADR 003: C4/C5 Execution Plane & RLM Doctrine

**Status**: Applied / Immutable  
**Cycles**: C4 (Execution Plane) + C5 (RLM Core Loop)

Compounding, ultra-terse expert doctrine covering PlanIR deterministic execution (C4) and Rag-Like-Models (RLM) core loops (C5). Derived empirically from exact-once guarantees, fail-closed assertions, and strict semantic boundaries.

## 1. Core Invariants & Architecture Kernel

*   **Strict DAG Topology**: `contracts` <- `runtime` <- `infra` <- `api`. AST-enforced. Violations map to immediate CI failure.
*   **Codec Monopoly**: `model_dump` and `model_validate` are restricted **EXCLUSIVELY** to `contracts/codec.py`. Use `parse_contract`/`pack_contract` at all other seams. AST-gated.
*   **Run Ledger Supremacy**: `run_id` parity guarantees idempotency (`ON CONFLICT DO NOTHING`). Phase-3 DB faults (status/budget updates) must map to HTTP 500. No false 201s.
*   **O(1) Event Dedupe**: Guarded by PostgreSQL GIN index. JSONB containment `ev::jsonb @> '{"type":...}'` eliminates silent N+1 Python iterations.

## 2. PlanIR & Dual-Engine Sandboxing (C4)

Code execution (`StepKind.CODE_EXEC`) is a first-class node in the DAG. Execution engines are decoupled from LLM surfaces.

### 2.1 Deterministic Fallback Routing
Engine selection is pure, AST-based, and deterministic. No heuristic/LLM fuzzing.
*   **Monty (Default)**: Ultra-fast local sandbox. Restricted `_SAFE_BUILTINS` (no imports, `exec`, `eval`). Host-funcs strictly shimmed via injected dictionary: `tool`, `blob_get`, `emit`, `budget`. Optional Ty preflight checks AST structure before run.
*   **PTC (Fallback)**: Any `Import`/`ImportFrom` detected via `needs_ptc()` AST-walk routes strictly to the Python Temporal Container. Checkpoint-first state persistence via `ExecSession` artifacts per chunk. Failures to persist abort the runner.

### 2.2 PlanIR ABI & Toposort
*   **Node Identity**: Identity is stable `node_id = blake2b-16(orjson[kind, deps, payload])`.
*   **Execution Order**: Kahn's Toposort; tied keys break deterministically via `sorted(node_id)`.

### 2.3 Budget & Trace Cost Policy
*   Limits are pure structs enforced across `step_code_exec` and `step_model_call`. Breaches emit typed `BudgetExceeded` -> mapped to `Err(VALIDATION)`.
*   Trace payload `trace.meta.cost` derives strictly from persisted database usage. `estimated=null` is a regression.

## 3. RLM (Rag-Like-Models) Core Loop (C5)

RLM operates purely on metadata and pointers. Raw chunk corpus never clogs the primary context window.

### 3.1 Provenance-First Handles
*   **ChunkRef Monopoly**: `ChunkRef(blob_id, off, len, sha)` traverses all boundaries. Raw chunk text lives exclusively in `infra/repos/artifact_repo.py`.
*   **Hard Provenance Validators**: `Note` and `Synthesis` schemas enforce `refs` tuples as non-empty. Uncited claims fail fast on `parse_contract`.
*   **Retrieval Determinism**: `DocIndexRepo.search_refs` ordered by FTS `ts_rank` DESC + tie-break `chunk_sha` ASC.

### 3.2 Bounded Map/Reduce Subcalls
*   **O(1) Root Prompt**: Bounded by chunk count, not bytes. `EnvImpl.meta()` injects strictly chunk IDs, counts, and sizes.
*   **Subcall Execution**: Loop depth is capped (`max_depth=1`). Map/reduce loops strictly terminate via `FinalAnswer` or explicitly typed `BudgetExceeded(where='rlm.subcall')`.
*   **Memoization & Zero-Recompute**: `io_freeze_repo` keys via `subcall_key('subcall', {'prompt': p})`. Same run + same chunk hash = total zero re-compute.

## 4. Replay & Freeze Doctrine

*   **Explicit Freeze Miss Shape**: `maybe_frozen(run_id, step_idx, key)` must emit exact schema invariant on miss: `{answer:None, tool_calls:[], raw_json:None, err:pack_contract(Err(...))}`.
*   **Node-N Replay Granularity**: CLI & fork requests map nodes to execution steps via `PLAN_NODE_BASE_STEP`. `fork_workflow` precisely replays downstream operations.
*   **Golden Trace Drift**: Traces (`rlm_golden_map.jsonl`, etc.) **NEVER** auto-regenerate. Schema drift maps to hard CI failure until operator explicitly acknowledges via `make refresh-rlm-golden`.

## 5. Snippets & Walkthroughs

### 5.1 Executor Route Diagram
```python
# infra/executor/selector.py
def route(plan: CodePlan) -> Executor:
    # Deterministic fallback driven by pure AST check.
    if needs_ptc(plan.code): # Checks for ast.Import / ast.ImportFrom
        return ptc_executor
    return monty_executor
```

### 5.2 RLM Chunking & Provenance Flow
```python
# Extract from runtime/usecases/rlm_map_reduce.py
def map_chunk(ref: ChunkRef, text: str) -> list[Note]:
    # Enforces ChunkRef persistence across boundaries
    # Model response mapped strictly to strict Note format
    raw_notes = parse_contract(list[Note], llm_query(...))
    for n in raw_notes:
        assert len(n.refs) > 0 # field_validator enforces this
```

### 5.3 O(1) Event Append via GIN
```sql
-- alembic/versions/c4d5_event_gin_idx.py
-- Enables instantaneous deduplication lookup on live replays
CREATE INDEX ix_event_ev_gin ON event USING GIN (ev jsonb_path_ops);

-- Dedupe constraint
SELECT seq FROM event WHERE ev::jsonb @> '{"type": "budget.watermark", "payload": {...}}';
```