# ADR 004: Kernel Execution, Immutable Ledger, Plugin SPI & UI Substrate

## 1. Directive & Context
Ship live value via strict topology, verifiable execution, and deterministic UI.
No mocks. All assertions backed by reproducible SQL rows, AST gates, or live provider traffic.

## 2. Kernel Doctrine
*   **DAG Enforced:** `contracts` <- `runtime` <- `infra` <- `api`. `test_import_layers.py` fails CI on breach.
*   **Codec Monopoly:** `model_dump`/`model_validate` ONLY in `contracts/codec.py`. Downstream code uses `parse_contract`/`pack_contract` (`StoredEnvelope`).
*   **Envelope Seam:** Domain-specific structs (never mega-unions). Boundary exceptions mapped to `Err` (`ContractModel`).
*   **Immutability:** `RunRepo`/`StepRepo` are append-only. `DBOS` workflow handles retries. No partial persistence; phase-3 faults -> 500.

## 3. DBOS Durable Execution & RLM
*   **Execution Topology:**
    *   **DBOS Setup:** Register workflows -> `DBOS(config)` -> Lifespan: Engine -> `_ctx.init()` -> `DBOS.launch()`.
    *   **Idempotency:** `pg_insert ON CONFLICT DO NOTHING`. `seq` generation uses `max(seq)+1` within step transaction.
    *   **Durable Submits:** `asyncio.wait_for(handle.get_result(), timeout)` prevents deadlocks on stall.
*   **Freeze/Replay Seam:** Deterministic cache key (`call_key = sha256(json({kind,args}))[:32]`). Miss returns `{answer:None, tool_calls:[], raw_json:None, err:pack_contract(Err(...))}`.
*   **Code Exec (Monty vs PTC):**
    *   `needs_ptc`: AST import detector. Imports -> PTC (`async def` wrap). No imports -> Monty (host-func only, no `eval`/`exec`).
*   **RLM Constraints:**
    *   Refs are mandatory. `rlm_loop` pre-map guard returns `Err(validation)` if refs empty -> zero `llm_query` calls.
    *   Budget watermark: `limit<=0` means unbounded. Breaches emit `BudgetExceeded.where='rlm.subcall'`.

### Durable DBOS Flow
```mermaid
sequenceDiagram
    participant UI
    participant API
    participant DBOS
    participant DB
    UI->>API: POST /runs {run_id}
    API->>DB: create_run() [Phase 1]
    API->>DBOS: start_workflow() [Phase 2]
    API->>DB: set_run_status() [Phase 3 fail-closed]
    API-->>UI: 201 Created
    UI->>API: GET /runs/{run_id}/events
    loop SSE Stream
        DBOS->>DB: append_event(seq=max+1)
        DB-->>API: tail events
        API-->>UI: EventEnvelope data frame
    end
```

## 4. Console UX Substrate (C6)
Strict TS UI (`exactOptionalPropertyTypes=true`) layered on Next.js App Router, Shadcn, TanStack Query, and Orval.

*   **URL as Single Source of Truth:** `?tab=diff&step=2`. No transient `useState` for deep-linkable views.
*   **Generated Orval API:** Bound to `tests/snapshots/openapi.json`. Re-running `pnpm gen:api` is deterministic.
*   **List Virtualization:** `react-virtual` `VList` powers dense runs table.
*   **SSE Resilience:** `EventSource` write-through to `queryClient`. Reconnects via `Last-Event-ID` header (or `?last_event_id=N` alias). Deduped via `reduceEvent`.

### Snippets: Query Keys & Data Loading
```typescript
// Query Key Monopoly: No raw arrays
export const qk = {
  runs: (f: Record<string, unknown>) => ["runs", f] as const,
  run: (id: string) => ["run", id] as const,
  events: (runId: string) => ["events", runId] as const,
};

// Infinite Query + Keyset Cursor
export function useRuns(filters: any) {
  return useInfiniteQuery({
    queryKey: qk.runs(filters),
    initialPageParam: undefined,
    queryFn: ({ pageParam }) => getRuns({ ...filters, cursor: pageParam }),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
}
```

### Snippets: Backend Keyset List
```python
stmt = (
    select(RunRow, StepRow)
    .outerjoin(StepRow, and_(StepRow.run_id == RunRow.run_id, StepRow.step_idx == subq_last_idx))
    .order_by(RunRow.created_at.desc(), RunRow.run_id.desc())
    .limit(limit + 1)
)
```

## 5. Plugin Ecosystem & Agentkit (C7)
Extensibility is fail-fast, duplicate-crashing, and interface-thin.

*   **SPI Interfaces (`agentkit.spi`):** `ToolProvider`, `Executor`, `Store`, `ModelProvider`.
*   **Extras Isolation:** Provider modules (`agentkit-mcp`, `agentkit-ptc`) delegate to `infra.*` via `_opt()` runtime loader. No module-level hard deps.
*   **Template Guard:** `make template-test` executes `copier copy` -> `uv sync` -> `copier update` to detect scaffold drift.

### Snippets: Strict Entry-Point Loader
```python
def load(group: str) -> dict[str, object]:
  eps = entry_points().select(group=group)
  out = {}
  for ep in eps:
    if ep.name in out: raise RuntimeError(f"dup plugin id: {ep.name}")
    out[ep.name] = ep.load()
  return out
```

## 6. Ship Gates & Proofs
1.  **Kill-Resume Harness:** `RUN_DBOS_KILL_HARNESS=1` verifies 0 duplicate steps, unique `seq`, and unique `artifact_id` after `SIGKILL`.
2.  **Live Signoff:** Machine-runnable `./scripts/tutorial04_signoff.sh` auto-selects free `POSTGRES_PORT` and produces `ship-matrix-04.md`.
3.  **Trace Exporter:** Derived from persisted usage (`trace.meta.cost`), exported inline via `/admin/runs/{id}/trace/content`.
