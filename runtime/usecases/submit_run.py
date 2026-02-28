"""submit_run usecase: create run row then delegate to DurableRunner.

Route stays thin: create_run → submit → return result.
"""

from __future__ import annotations

from contracts.agent import RunInput, RunOutput
from contracts.errors import Blame, Err, Kind
from contracts.run import RunSpec
from runtime.ports.durable import DurableRunner
from runtime.ports.store import RunStore


async def submit_run(
    run_id: str,
    inp: RunInput,
    *,
    durable_runner: DurableRunner,
    run_store: RunStore | None = None,
    create: bool = True,
) -> RunOutput | Err:
    """Create run row (PENDING), then submit to durable workflow.

    Returns RunOutput on success, Err on model or DB failure.
    Idempotent: duplicate run_id reuses existing workflow checkpoint.
    """
    if create:
        if run_store is None:
            return Err(
                kind=Kind.VALIDATION,
                retryable=False,
                blame=Blame.SYS,
                msg="submit_run(create=True) requires run_store",
            )
        spec = RunSpec(user_text=inp.user_text)
        create_err = await run_store.create_run(run_id, spec)
        if isinstance(create_err, Err):
            return create_err
    return await durable_runner.submit(run_id, inp)
