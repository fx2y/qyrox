"""list_runs usecase: paginated run list via RunStore."""

from contracts.api import RunListQuery, RunListView
from contracts.errors import Err
from runtime.ports.store import RunStore


async def list_runs(store: RunStore, query: RunListQuery) -> RunListView | Err:
    return await store.list_runs(query)
