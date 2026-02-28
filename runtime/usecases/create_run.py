"""create_run usecase: validate spec, persist via RunStore. (C2B: caller provides run_id)"""

from contracts.errors import Err
from contracts.run import RunSpec, RunStatus, RunView
from runtime.ports.store import RunStore


async def create_run(store: RunStore, run_id: str, spec: RunSpec) -> None | Err:
    """Create a run row. Returns None on success or Err on DB failure."""
    return await store.create_run(run_id, spec)
