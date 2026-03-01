# Contracts & Codec
- **ContractModel**: Base kernel. `frozen=True, extra='forbid'`. Small explicit unions; shun mega-unions.
- **Codec Seam**: `model_validate`/`model_dump` strictly confined to `contracts/codec.py` (AST-gated). External code MUST use `pack_contract`/`parse_contract`.
- **Validation/Errors**: Boundary exceptions mapped to `Err` envelope. Never `try/except/pass` (use module-level `contextlib.suppress`).
- **Migrations**: Sequential upcasts (`v`->`v+1`). Bumps demand fixtures & OpenAPI snapshot regen (`tests/snapshots/openapi.json`).
- **Tool Schemas**: Use `input_schema` (bypasses Pydantic v2 `schema` shadow). Empty dict `{}` valid for no-arg (check `schema is None`).
- **RLM Chunks**: `ChunkRef(blob_id,off,len,sha)` = sole boundary. Validators REJECT empty `refs` (fail-fast uncited claims). Prompts use chunk metadata, never raw body.