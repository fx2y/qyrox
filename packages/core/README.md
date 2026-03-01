# agentkit-core

Stable public API layer over the qyrox runtime.

## Install

```bash
pip install agentkit-core            # core + pydantic only
pip install agentkit-core[ui]        # + FastAPI/uvicorn
pip install agentkit-core[mcp]       # + MCP client
pip install agentkit-core[dbos]      # + DBOS transact
pip install agentkit-core[all]       # all extras
```

## Stable surface

```python
from agentkit.contracts import ContractModel, Err, RunStatus
from agentkit.spi import ToolProvider, Executor, Store, TraceExporter
```

## API stability policy

| Module | Status | Guarantee |
|--------|--------|-----------|
| `agentkit.contracts` | **stable** | No breaking changes within major version |
| `agentkit.spi` | **stable** | SPI protocols only grow; never shrink |
| `agentkit.plugins` | **stable** | `load(group)` signature fixed |
| `agentkit.cli` | **stable** | Commands additive; flags may expand |
| `agentkit.experimental.*` | **unstable** | May change or be removed at any time |

### No deep imports

Never import from `contracts.*`, `runtime.*`, `infra.*`, or `api.*` directly.
Use `agentkit.contracts` and `agentkit.spi` exclusively.

```python
# ✅ correct
from agentkit.contracts import ContractModel

# ❌ forbidden (deep import)
from contracts.base import ContractModel
```

### Plugin SPI versioning

The SPI group namespace is the stable API: `agentkit.tool_providers`, `agentkit.executors`,
`agentkit.stores`, `agentkit.model_providers`. Never rename these groups.
Plugin packages declare entry points under these groups — the group name is a
permanent external API.

### Extras isolation

Core imports zero optional deps. Optional provider functionality is always:
1. Declared in `[project.optional-dependencies]` — never in `dependencies`
2. Loaded lazily via `agentkit._opt(import_path)` at call time, not module level
3. Registered via entry points — never imported at the top of core modules

### Extension policy

- **Add** new SPI methods with defaults → backward compatible
- **Remove** SPI methods → requires major version bump + 1-release deprecation cycle
- **New entry-point group** → always additive; safe
- Experimental modules graduate to stable via explicit promotion (not accidental use)

## Experimental

Anything under `agentkit.experimental.*` is unstable and may change without notice.

