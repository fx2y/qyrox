"""get_run usecase: fetch a run by id via RunStore; returns RunView, None, or Err."""

from contracts.errors import Err
from contracts.run import RunView
from runtime.ports.store import RunStore


async def get_run(store: RunStore, run_id: str) -> RunView | None | Err:
    return await store.get_run(run_id)
