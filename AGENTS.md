# CORE
Sys: uv only (no poetry). pyproject.toml drives env. py3.12+ (PEP 695 generics, no TypeVar). Pyright std. B008 ignored in ruff.
Arch: `contracts` <- `runtime` <- `infra` <- `api`. Strict DAG (CI AST-enforced).
Ports: DB failures -> fail closed (HTTP 500/rollback). Env misconfig -> fail fast (HTTP 503 preflight).
See `.codex/rules/*` for domain rules.
