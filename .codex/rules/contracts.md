# Contracts & Codec
- **ContractModel**: `frozen=True, extra='forbid'`. Small explicit unions. Extend via Optional fields.
- **Codec Seam**: `contracts/codec.py` exclusively owns `model_validate`/`model_dump`. External = `pack_contract`/`safe_parse_contract`.
- **Exceptions**: Exceptions die at boundaries -> `Err` envelope. Never `try/except/pass`; use module `contextlib.suppress`.
- **Migrations**: Sequential (`v`->`v+1`). Bumps require fixtures & OpenAPI regen.
- **Tools**: Use `input_schema` (bypass v2 shadow). `{}` is valid no-arg.
- **RLM**: `ChunkRef(blob_id,off,len,sha)` ONLY. REJECT empty `refs`. O(chunk_count) prompts.
