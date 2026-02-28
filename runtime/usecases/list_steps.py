"""list_steps usecase: return ordered steps for a run via StepStore."""

from contracts.api import StepListView, StepView
from contracts.errors import Err
from runtime.ports.store import StepStore


async def list_steps(store: StepStore, run_id: str) -> StepListView | Err:
    result = await store.list_steps(run_id)
    if isinstance(result, Err):
        return result
    steps: tuple[StepView, ...] = tuple(result)
    return StepListView(run_id=run_id, steps=steps)
