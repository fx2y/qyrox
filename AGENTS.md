# Qyrox Architecture Kernel
Compounding, ultra-terse expert rule-set.

## Core Immutable Directives
1. **Strict DAG**: `contracts` <- `runtime` <- `infra` <- `api`. AST-enforced. Ambiguity -> `runtime`.
2. **Codec Monopoly**: `model_dump`/`model_validate` ONLY in `contracts/codec.py`. Use `pack_contract`/`parse_contract` elsewhere. Decode faults -> `Err(db)`.
3. **DBOS Supremacy**: DBOS owns orchestration & retries (`_MAX_RETRIES=0`). Cache `DBOSAgent` (singleton-per-name). Await async handles via `asyncio.wait_for`.
4. **Append-Only Ledger**: Idempotent via PK/`run_id`. Events deduped via GIN `@>`. Phase-3 faults -> HTTP 500.
5. **Freeze & Replay**: Deterministic `sha256(json)`. Miss yields `{answer:None,tool_calls:[],raw_json:None,err:pack_contract(...)}`. Run_id mismatches 422 preflight.
6. **Code Exec & RLM**: AST-routed: imports -> PTC (`async def` wrap), none -> Monty. `ChunkRef` is universal ID. Empty refs fail-fast pre-subcall. Prompts O(chunk_count) max.
7. **Budget & Trace**: Pure budget policy limits. Trace cost MUST derive from persisted usage. Gateway limits model recursion.
8. **UI & API State**: URL drives UI state. Additive optional API fields. SSE prefers `Last-Event-ID` header, `?last_event_id=` query fallback.

Deep-dives: `.codex/rules/`
