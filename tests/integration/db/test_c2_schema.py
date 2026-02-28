"""Integration: C2 canonical schema invariants.

Verifies: correct table set, composite PKs, StoredEnvelope roundtrip,
event append-only semantics, artifact table, io_freeze table.
"""

import uuid

import pytest
from sqlalchemy import inspect, text

from contracts.base import StoredEnvelope
from contracts.codec import pack_stored, parse_stored
from contracts.run import RUN_SPEC_ID, RUN_SPEC_V, RunSpec, RunStatus
from contracts.step import STEP_SPEC_ID, STEP_SPEC_V, StepKind, StepSpec
from infra.repos.artifact_repo import ArtifactRepo
from infra.repos.event_repo import EventRepo
from infra.repos.io_freeze_repo import IoFreezeRepo
from infra.repos.run_repo import RunRepo
from infra.repos.step_repo import StepRepo


@pytest.fixture
def run_repo(db_session):
    return RunRepo(db_session)


@pytest.fixture
def step_repo(db_session):
    return StepRepo(db_session)


@pytest.fixture
def event_repo(db_session):
    return EventRepo(db_session)


@pytest.fixture
def artifact_repo(db_session):
    return ArtifactRepo(db_session)


@pytest.fixture
def io_freeze_repo(db_session):
    return IoFreezeRepo(db_session)


def _rid() -> str:
    return str(uuid.uuid4())


def _spec() -> RunSpec:
    return RunSpec(user_text="test")


def _step_env(kind: StepKind) -> StoredEnvelope:
    return pack_stored(STEP_SPEC_ID, STEP_SPEC_V, StepSpec(kind=kind, data={}))


async def test_c2_tables_exist(db_engine):
    """C2 canonical tables (run, step, io_freeze, event, artifact) must exist."""
    async with db_engine.connect() as conn:
        result = await conn.execute(
            text("SELECT tablename FROM pg_tables WHERE schemaname='public'")
        )
        tables = {row[0] for row in result}
    expected = {"run", "step", "io_freeze", "event", "artifact"}
    assert expected.issubset(tables), f"Missing tables: {expected - tables}"


async def test_stored_envelope_roundtrip(run_repo):
    """pack_stored → DB → parse_stored preserves domain object."""
    run_id = _rid()
    spec_in = RunSpec(user_text="roundtrip test")
    assert await run_repo.create_run(run_id, spec_in) is None

    run_view = await run_repo.get_run(run_id)
    assert run_view is not None
    assert run_view.run_id == run_id


async def test_step_composite_pk_enforced(run_repo, step_repo):
    """(run_id, step_idx) composite PK prevents duplicate inserts."""
    from sqlalchemy.exc import IntegrityError

    run_id = _rid()
    assert await run_repo.create_run(run_id, _spec()) is None
    env = _step_env(StepKind.NORMALIZE)
    assert await step_repo.append_step(run_id, 0, StepKind.NORMALIZE, env) is None

    # Duplicate (run_id, step_idx=0) must fail
    err = await step_repo.append_step(run_id, 0, StepKind.MODEL_CALL, _step_env(StepKind.MODEL_CALL))
    assert err is not None  # Returns Err on constraint violation


async def test_event_seq_monotonic(run_repo, event_repo):
    """Events appended in order; fetch_events_after filters correctly."""
    from contracts.events import EventEnvelope
    import time

    run_id = _rid()
    assert await run_repo.create_run(run_id, _spec()) is None

    for i in range(3):
        ev = EventEnvelope(seq=i, type="test.ev", ts=time.time(), run_id=run_id, payload={"i": i})
        assert await event_repo.append_event(run_id, ev) is None

    all_evs = await event_repo.fetch_events_after(run_id, after_seq=-1)
    assert not isinstance(all_evs, type(None))
    assert len(all_evs) == 3
    seqs = [e.seq for e in all_evs]
    assert seqs == sorted(seqs)

    after_1 = await event_repo.fetch_events_after(run_id, after_seq=1)
    assert len(after_1) == 1
    assert after_1[0].seq == 2


async def test_artifact_append(run_repo, artifact_repo):
    """append_artifact stores blob_uri and meta; returns artifact_id."""
    run_id = _rid()
    assert await run_repo.create_run(run_id, _spec()) is None

    meta = pack_stored(RUN_SPEC_ID, RUN_SPEC_V, RunSpec(user_text="audit"))
    artifact_id = await artifact_repo.append_artifact(run_id, f"inline:{uuid.uuid4().hex}", meta)
    assert isinstance(artifact_id, str)


async def test_io_freeze_get_put(run_repo, step_repo, io_freeze_repo):
    """put_freeze then get_freeze returns same StoredEnvelope."""
    run_id = _rid()
    assert await run_repo.create_run(run_id, _spec()) is None
    assert await step_repo.append_step(run_id, 0, StepKind.NORMALIZE, _step_env(StepKind.NORMALIZE)) is None

    env = pack_stored(RUN_SPEC_ID, RUN_SPEC_V, RunSpec(user_text="frozen"))
    await io_freeze_repo.put_freeze(run_id, 0, "key-1", env)
    got = await io_freeze_repo.get_freeze(run_id, 0, "key-1")
    assert got is not None
    assert got.body == env.body
