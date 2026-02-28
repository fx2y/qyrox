"""create_run usecase: validate envelope, persist via RunStore, return RunCreateResponse."""

from contracts.errors import Err
from contracts.run import RunCreateResponse, RunInputEnvelope, RunStatus
from runtime.ports.store import RunStore


async def create_run(store: RunStore, envelope: RunInputEnvelope) -> RunCreateResponse | Err:
    result = await store.create_run(envelope)
    if isinstance(result, Err):
        return result
    return RunCreateResponse(id=result, status=RunStatus.PENDING)
