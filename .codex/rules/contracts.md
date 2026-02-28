# CONTRACTS
Rule: Inherit `ContractModel` (`frozen=True`, `extra='forbid'`). Mutable structs stay inside `runtime/`.
Codec: `contracts/codec.py` holds dict<->model monopoly. ONLY entry for `model_dump`/`model_validate`. CI enforced.
Upcasts: Sequential (`v -> v+1`). Identity = `from_v == to_v`. No version skips. Fixture per bump.
Scope: Small models, explicit versions. Domain families (run, step), no mega-unions.
Testing: Validate forbid-extra via `model_validate({bad:val})`, not kwargs.
