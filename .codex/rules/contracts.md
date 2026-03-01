# Models & Ledger
**ContractModel**: Base for domain models. `frozen=True, extra='forbid'`. Small families, no mega-unions.
**Codec Monopoly**: ONLY `contracts/codec.py` can `model_dump`/`model_validate` (AST-enforced). Use `pack_stored`/`parse_stored` for JSONB persistence.
**Upcasts**: Sequential `v`->`v+1`. Identity=`from==to`. Requires fixtures.
**Ledger**: Append-only `EventRepo`/`StepRepo`. Caller `run_id` as idempotency key via `pg_insert..on_conflict_do_nothing`.
**Events**: Source of truth. Dedupe by semantic type+payload pre-allocation (`MAX(seq)+1`). No timestamp resumes.
**API Sync**: POST `/runs` 3-phase commit (Create->Submit->Status). Fails closed on Phase-3 DB fault.