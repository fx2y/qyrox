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

## Experimental

Anything under `agentkit.experimental.*` is unstable and may change without notice.
