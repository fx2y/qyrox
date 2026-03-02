"""C2E.2 / C4F.2: Kill-mid-step resume harness.

Tests DBOS crash recovery semantics using subprocess-based kill -9 simulation.
Requires real DBOS system DB (DBOS_SYSTEM_DATABASE_URL env var).
Skipped automatically when DBOS config is unavailable.

Strategy:
 1. Spawn a child process running a slow DBOS workflow step.
 2. Kill -9 the process mid-step.
 3. Restart the app (new process).
 4. Assert the workflow resumed with exactly-once semantics:
    - No duplicate step rows
    - Event seqs monotonically increasing, no dups
    - Artifact IDs globally unique

Simpler unit-level assertions (no real kill -9) are included as proof of
the idempotency guarantees that make recovery safe.
"""

from __future__ import annotations

import os
import signal
import socket
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

import pytest

_DBOS_URL = os.environ.get("DBOS_SYSTEM_DATABASE_URL", "")
_DB_URL = os.environ.get("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost/agent")

_needs_dbos = pytest.mark.skipif(
    not _DBOS_URL,
    reason="DBOS_SYSTEM_DATABASE_URL not set; skip crash harness",
)
_needs_harness = pytest.mark.skipif(
    os.environ.get("RUN_DBOS_KILL_HARNESS") != "1",
    reason="Set RUN_DBOS_KILL_HARNESS=1 to run kill -9 crash-resume harness.",
)

_REPO_ROOT = Path(__file__).resolve().parents[3]


# ─── idempotency unit assertions (no kill -9 needed) ─────────────────────────


class TestIdempotentSteps:
    """Verify that on_conflict_do_nothing makes step re-execution side-effect-free."""

    def test_step_records_have_unique_constraint(self) -> None:
        """StepRow(run_id, step_idx) is a composite PK; duplicate inserts are silently dropped."""
        # This is structural: confirmed by migration DDL.
        # If the constraint were absent, re-execution would produce duplicate rows.
        from infra.db.models import StepRow

        pk_cols = {c.name for c in StepRow.__table__.primary_key}  # type: ignore[union-attr]
        assert "run_id" in pk_cols
        assert "step_idx" in pk_cols

    def test_event_rows_have_unique_constraint(self) -> None:
        """EventRow(run_id, seq) is a composite PK; duplicate event appends silently drop."""
        from infra.db.models import EventRow

        pk_cols = {c.name for c in EventRow.__table__.primary_key}  # type: ignore[union-attr]
        assert "run_id" in pk_cols
        assert "seq" in pk_cols

    def test_io_freeze_rows_have_unique_constraint(self) -> None:
        """IoFreezeRow(run_id, step_idx, call_key) is PK; cache entries are idempotent."""
        from infra.db.models import IoFreezeRow

        pk_cols = {c.name for c in IoFreezeRow.__table__.primary_key}  # type: ignore[union-attr]
        assert "run_id" in pk_cols
        assert "step_idx" in pk_cols
        assert "call_key" in pk_cols

    def test_event_dedupe_uses_single_sql_query(self) -> None:
        """_find_existing_event_seq must emit 1 SQL query via @> containment, not fetchall."""
        import asyncio

        class _MockResult:
            def scalar_one_or_none(self):
                return None

        queries: list[object] = []

        class _MockSession:
            async def execute(self, stmt):
                queries.append(stmt)
                return _MockResult()

        from infra.dbos.steps import _find_existing_event_seq

        asyncio.run(
            _find_existing_event_seq(_MockSession(), "run-x", "run.started", {"status": "RUNNING"})
        )
        assert len(queries) == 1, "Expected 1 SQL query, got multiple (Python scan detected)"


_SLOW_WORKER = """
import asyncio, os, sys, time

# Worker script: starts a DBOS app, posts a run, then sends its pid so parent can kill it.
# A slow model gateway is injected to give the parent time to kill mid-step.

REPO_ROOT = {repo_root!r}
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from contracts.agent import RunOutput
from contracts.base import ContractMeta
from runtime.ports.model import RunResult


class _HarnessGateway:
    def __init__(self, model_id: str, run_id: str | None = None) -> None:
        self._model_id = model_id
        self._run_id = run_id

    async def run_tracked(self, inp):
        delay = float(os.environ.get("QYROX_HARNESS_GATEWAY_DELAY", "0"))
        if delay > 0:
            await asyncio.sleep(delay)
        return RunResult(
            output=RunOutput(meta=ContractMeta(id="agent", v=1), answer="harness ok"),
            model_id=self._model_id,
            raw_json='{{"harness":true}}',
            tool_calls=(),
        )

    async def run(self, inp):
        return (await self.run_tracked(inp)).output

async def main():
    # Minimal app bootstrap
    os.environ.setdefault("DATABASE_URL", "{db_url}")
    os.environ.setdefault("DBOS_SYSTEM_DATABASE_URL", "{sys_url}")
    os.environ.setdefault("MODEL_ID", "test")

    from infra.settings import get_settings, load_dotenv
    load_dotenv()
    get_settings.cache_clear()

    import infra.model.pydantic_ai_gateway as gateway_mod

    gateway_mod.PydanticAIModelGateway = _HarnessGateway

    from api.main import create_app
    import uvicorn
    config = uvicorn.Config(create_app(), host="127.0.0.1", port={port}, log_level="error")
    server = uvicorn.Server(config)
    # Start serving in background; wait for actual bind before signalling parent.
    serve_task = asyncio.create_task(server.serve())
    deadline = time.monotonic() + 15
    while not server.started:
        if time.monotonic() > deadline:
            print("READY_TIMEOUT", flush=True)
            return
        await asyncio.sleep(0.05)
    print("READY", flush=True)
    await serve_task

asyncio.run(main())
"""


def _worker_env(delay_seconds: float) -> dict[str, str]:
    env = os.environ.copy()
    env["DATABASE_URL"] = env.get("DATABASE_URL", _DB_URL)
    env["DBOS_SYSTEM_DATABASE_URL"] = env.get("DBOS_SYSTEM_DATABASE_URL", _DBOS_URL)
    env["MODEL_ID"] = "test"
    env["QYROX_HARNESS_GATEWAY_DELAY"] = str(delay_seconds)
    pythonpath = env.get("PYTHONPATH")
    root = str(_REPO_ROOT)
    env["PYTHONPATH"] = root if not pythonpath else f"{root}{os.pathsep}{pythonpath}"
    return env


def _start_worker(script_path: Path, *, delay_seconds: float) -> subprocess.Popen[bytes]:
    proc = subprocess.Popen(
        [sys.executable, str(script_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=_worker_env(delay_seconds),
    )
    assert proc.stdout is not None
    line = proc.stdout.readline().decode().strip()
    if line == "READY":
        return proc
    stderr_out = proc.stderr.read(4000).decode(errors="replace") if proc.stderr else ""
    proc.kill()
    pytest.fail(f"worker did not start cleanly: {line!r}\nstderr:\n{stderr_out}")


def _read_run_snapshot(
    run_id: str,
) -> tuple[str | None, list[tuple[int, int]], list[int], list[str]]:
    import asyncio

    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    async def _check():
        eng = create_async_engine(_DB_URL)
        async with eng.connect() as conn:
            run_row = (
                await conn.execute(
                    text("SELECT status FROM run WHERE run_id=:rid"),
                    {"rid": run_id},
                )
            ).scalar_one_or_none()
            dup_step_rows = (
                await conn.execute(
                    text(
                        "SELECT step_idx, COUNT(*) FROM step WHERE run_id=:rid "
                        "GROUP BY step_idx HAVING COUNT(*)>1"
                    ),
                    {"rid": run_id},
                )
            ).fetchall()
            dup_steps = [(int(row[0]), int(row[1])) for row in dup_step_rows]
            seqs = [
                int(row[0])
                for row in (
                    await conn.execute(
                        text("SELECT seq FROM event WHERE run_id=:rid ORDER BY seq"),
                        {"rid": run_id},
                    )
                ).fetchall()
            ]
            artifact_ids = [
                str(row[0])
                for row in (
                    await conn.execute(
                        text("SELECT artifact_id FROM artifact WHERE run_id=:rid"),
                        {"rid": run_id},
                    )
                ).fetchall()
            ]
        await eng.dispose()
        return run_row, dup_steps, seqs, artifact_ids

    return asyncio.run(_check())


def _wait_for_run_status(run_id: str, allowed: set[str], *, timeout_seconds: float) -> str | None:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        status, _, _, _ = _read_run_snapshot(run_id)
        if status in allowed:
            return status
        time.sleep(0.1)
    return None


def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _write_worker(tmp_path: Path, *, port: int) -> Path:
    script_path = tmp_path / "worker.py"
    script_path.write_text(
        _SLOW_WORKER.format(
            db_url=_DB_URL,
            sys_url=_DBOS_URL,
            repo_root=str(_REPO_ROOT),
            port=port,
        )
    )
    return script_path


@pytest.mark.slow
@_needs_dbos
@_needs_harness
def test_live_post_runs_completes_without_stalling(tmp_path) -> None:
    """Live POST /runs must finish and advance the ledger under real DBOS."""
    port = _pick_free_port()
    script_path = _write_worker(tmp_path, port=port)
    proc = _start_worker(script_path, delay_seconds=0.0)
    run_id = str(uuid.uuid4())

    try:
        import httpx

        response = httpx.post(
            f"http://127.0.0.1:{port}/runs",
            json={"run_id": run_id, "user_text": "hello"},
            timeout=10,
        )
        assert response.status_code == 201, response.text
        assert _wait_for_run_status(run_id, {"DONE"}, timeout_seconds=10) == "DONE"
        _, dup_steps, seqs, artifact_ids = _read_run_snapshot(run_id)
    finally:
        proc.kill()
        proc.wait(timeout=10)

    assert dup_steps == []
    assert seqs, "Expected live POST /runs to append at least one event"
    assert len(artifact_ids) == len(set(artifact_ids))


@pytest.mark.slow
@_needs_dbos
@_needs_harness
def test_kill_and_resume_produces_no_duplicate_steps(tmp_path) -> None:
    """Subprocess kill -9 mid-run; restart proves DBOS resumes at last checkpoint.

    This test starts a real uvicorn process with DBOS enabled, posts a run,
    kills mid-step, restarts, and checks no duplicate step rows exist.

    Skipped if DBOS system DB is not reachable (checked above).
    """
    port = _pick_free_port()
    script_path = _write_worker(tmp_path, port=port)
    proc = _start_worker(script_path, delay_seconds=30.0)
    run_id = str(uuid.uuid4())
    post_outcome: dict[str, object] = {}

    def _post_run() -> None:
        import httpx

        try:
            post_outcome["response"] = httpx.post(
                f"http://127.0.0.1:{port}/runs",
                json={"run_id": run_id, "user_text": "hello"},
                timeout=60,
            )
        except Exception as exc:
            post_outcome["error"] = exc

    poster = threading.Thread(target=_post_run, daemon=True)
    proc2: subprocess.Popen[bytes] | None = None
    poster.start()

    try:
        running = _wait_for_run_status(run_id, {"RUNNING"}, timeout_seconds=10)
        assert running == "RUNNING", "workflow never advanced to RUNNING before kill"

        # Kill while the model step is intentionally sleeping.
        os.kill(proc.pid, signal.SIGKILL)
        proc.wait(timeout=10)
        poster.join(timeout=10)
        assert "response" not in post_outcome, "kill happened after POST /runs already returned"

        # Restart process with fast gateway so DBOS recovery can drain quickly.
        proc2 = _start_worker(script_path, delay_seconds=0.0)
        final_status = _wait_for_run_status(run_id, {"DONE", "ERR"}, timeout_seconds=20)
        assert final_status == "DONE", f"resume did not finish cleanly: {final_status!r}"
        _, dup_steps, seqs, artifact_ids = _read_run_snapshot(run_id)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=10)
        if proc2 is not None and proc2.poll() is None:
            proc2.kill()
            proc2.wait(timeout=10)

    assert dup_steps == [], f"Duplicate step rows after resume: {dup_steps}"
    # Seqs must be monotonically increasing (no gaps OK; no dups)
    assert seqs == sorted(seqs), f"Event seqs not monotonic: {seqs}"
    assert len(seqs) == len(set(seqs)), f"Duplicate event seqs: {seqs}"
    # Artifact IDs must be globally unique
    assert len(artifact_ids) == len(set(artifact_ids)), f"Dup artifact IDs: {artifact_ids}"
