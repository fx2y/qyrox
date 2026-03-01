"""get_step_detail usecase: single step detail via StepStore."""

from contracts.api import StepDetailView
from contracts.errors import Err
from runtime.ports.store import StepStore


async def get_step_detail(
    store: StepStore, run_id: str, step_idx: int
) -> StepDetailView | None | Err:
    return await store.get_step_row(run_id, step_idx)
