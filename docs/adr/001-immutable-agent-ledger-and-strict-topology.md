# ADR 001: Immutable Agent Ledger and Strict Topology

## 1. Context & Motivation
Agent execution inherently implies high non-determinism, vendor SDK lock-in, and opaque execution state. To build a resilient, replayable, and inspectable runtime, we enforce ultra-strict topology, immutable contracts, and append-only ledgering. The primary design goal is to fail at parse/compile-time rather than produce silent data drift during execution.

## 2. Core Decisions & Principles

### D1: The Strict Dependency DAG
Dependencies flow strictly inward: `api` -> `infra` -> `runtime` -> `contracts`.
- **`contracts/`**: Pure `pydantic` schemas defining system state. Zero execution behavior.
- **`runtime/`**: Pure business logic (Use Cases, Ports, Steps). Agnostic to HTTP, SQL, and LLM vendor SDKs.
- **`infra/`**: Vendor adapters (`SQLAlchemy`, `pydantic-ai`, `httpx`). Implements `runtime/ports`.
- **`api/`**: Thin `FastAPI` veneer acting as the dependency injection (DI) composition root.

**Enforcement**: A rigid `ast-grep` CI gate (`test_import_layers.py`) asserts imports. An `infra/` import creeping into `runtime/` immediately fails the build.

### D2: Frozen Contracts & Codec Monopoly
Models define the system's exact state. Schema drift is fatal to replayability.
- **Constraint**: All boundaries inherit `ContractModel` (`frozen=True, extra='forbid'`). Mutability inside contracts is banned.
- **Codec Monopoly**: Only `contracts/codec.py` is permitted to invoke `.model_validate()` and `.model_dump()`.
- **Sequential Upcasts**: Skipping versions is banned. `v -> v+1` sequentially composed via explicit registry.

```python
# contracts/codec.py is the ONLY authorized boundary for schema ingress/egress
def parse_contract(cls: Type[T], data: dict[str, Any]) -> T:
    return cls.model_validate(data) # ast-grep allows this here ONLY
```

### D3: Append-Only Ledger & Universal Blob Store
Postgres is treated as an immutable ledger, not a CRUD store.
- **Append-Only Repos**: Repositories (e.g. `StepRepo`) omit `update` methods. Updates are appended rows with monotonic sequences (`MAX(idx) + 1`).
- **Blob Audit Sink**: `ModelCallRecord` is dumped directly to the `blob` table as `bytes` (`application/json;schema=model_call`). Avoiding DDL columns for volatile LLM payloads isolates us from vendor API mutations.

### D4: Model Gateway Port & Test Doubles
`pydantic-ai` is walled securely behind `runtime/ports/model.py`.
- **Adapter Execution**: `run_tracked()` parses raw vendor messages, extracting `ToolCallInfo` explicitly and persisting the exact input/output payloads.
- **Double Injection**: `build_agent(model=FunctionModel(...))` ensures unit tests inject a pure local double without leaking `TestModel` into production config.

### D5: Deterministic Event Projection & Integer SSE
No `event` table exists. Events are deterministically projected on the fly from `run` and `step` facts.
- **Sequence Math**: `seq=0` (Run Start) -> `seq=2i+1` (Step `i` Start) -> `seq=2i+2` (Step `i` Done/Err).
- **Resilient SSE**: Clients use `Last-Event-ID` header with this exact integer sequence. Timestamp-based resumes are banned due to inherent race conditions.

```python
# runtime/events/projector.py
def project_run_events(run, steps):
    yield EventEnvelope(seq=0, event="run.started", data=run)
    for i, step in enumerate(steps):
        yield EventEnvelope(seq=(i*2)+1, event="step.started", data=step)
        yield EventEnvelope(seq=(i*2)+2, event="step.done", data=step)
```

## 3. Operational Mechanics & CLI Path

### Sync Execution
`POST /runs` wraps `execute_run()`. It completes synchronously and returns `DONE` or `ERR`. Background queues are explicitly deferred for the MVP.
**Warning**: `POST` latency equals model latency. The CLI explicitly assumes a "POST then tail" model (`cmd_run` -> `cmd_tail`).

### The Error Envelope
Exceptions never propagate across layer boundaries. `infra -> runtime` and `runtime -> api` conversions utilize an explicit `Err` contract. `execute_run` fails closed (rolls back DB transaction) on any store `Err`, turning it into an HTTP 500.

## 4. Known Blockers & Workarounds
1. **Tool Use Not Guaranteed**: The live model might skip the tool. **Fix**: Use fake-gateway tests for deterministic tool-path regression; live runs just test connectivity.
2. **Missing Env = Fast 503**: `ensure_model_gateway_config()` preflights missing keys before provider client init. **Fix**: Explicitly set `OPENAI_API_KEY` or `DEEPSEEK_API_KEY`.
3. **SSE Omits Tool Specific Events**: **Fix**: Inspect `tool_call` ledger rows for in-depth debug.
