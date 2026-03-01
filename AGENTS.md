# Qyrox Architecture Kernel
Compounding, ultra-terse expert rule-set.

## Core Immutable Directives
1. **Strict DAG**: `contracts` <- `runtime` <- `infra` <- `api`. AST-enforced. Ambiguity belongs in `runtime`.
2. **Codec Monopoly**: `model_dump`/`model_validate` exclusively in `contracts/codec.py`. Use `pack_contract`/`parse_contract` elsewhere.
3. **DBOS Supremacy**: DBOS owns orchestration & retries (`_MAX_RETRIES=0`). Handlers use `_async` APIs to prevent loop deadlocks. `handle.get_result()` MUST `asyncio.wait_for`.
4. **Append-Only Ledger**: `run_id` parity guarantees idempotency (`ON CONFLICT DO NOTHING`). Events deduped via GIN `@>` JSONB containment. Phase-3 DB faults -> HTTP 500.
5. **Freeze & Replay**: Deterministic `sha256(json)`. Freeze-miss ALWAYS yields live dict shape (`{answer:None,tool_calls:[],raw_json:None,err:...}`).
6. **Code Exec**: AST-routed: imports -> PTC, none -> Monty. Monty = explicit host-funcs. PTC = blank-line chunks via `async def` wrapper.
7. **Budget & Trace**: Pure budget policy limits. Trace cost driven by persisted usage (no nulls). Tool plane caps strictly (max 20), routing via compressed `tool_index`.
8. **RLM (Rag-Like-Models)**: `ChunkRef` is universal chunk ID. Prompts scale O(chunk_count), metadata only. Empty `refs` fail-fast on validation.

Deep-dives: `.codex/rules/`