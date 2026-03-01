"""Unit tests: CLI delegates to the HTTP API and preserves JSONL behavior."""

from __future__ import annotations

import json

import httpx

from runtime import cli


class _Response:
    def __init__(
        self,
        payload: dict[str, object],
        *,
        status_code: int = 200,
        text: str | None = None,
    ) -> None:
        self._payload = payload
        self.status_code = status_code
        self.text = text or json.dumps(payload)

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            request = httpx.Request("POST", "http://localhost:8000/runs")
            response = httpx.Response(
                self.status_code,
                request=request,
                text=self.text,
            )
            raise httpx.HTTPStatusError("boom", request=request, response=response)
        return None

    def json(self) -> dict[str, object]:
        return self._payload


class _Stream:
    def __init__(self, url: str, lines: list[str]) -> None:
        self.url = url
        self._lines = lines
        self.raise_called = False

    def __enter__(self) -> _Stream:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def raise_for_status(self) -> None:
        self.raise_called = True

    def iter_lines(self):
        yield from self._lines


def test_cmd_run_posts_then_tails(monkeypatch) -> None:
    calls: list[tuple[str, str]] = []

    def fake_post(url: str, json: dict[str, object], timeout: int) -> _Response:
        calls.append((url, json["user_text"]))  # type: ignore[index]
        return _Response({"id": "run-1", "status": "DONE"})

    def fake_tail(base_url: str, run_id: str) -> int:
        calls.append((base_url, run_id))
        return 0

    monkeypatch.setattr("httpx.post", fake_post)
    monkeypatch.setattr(cli, "cmd_tail", fake_tail)

    code = cli.cmd_run("http://localhost:8000/", "hello")

    assert code == 0
    assert calls == [
        ("http://localhost:8000/runs", "hello"),
        ("http://localhost:8000", "run-1"),
    ]


def test_cmd_tail_uses_runs_events_route(monkeypatch, capsys) -> None:
    seen: list[str] = []
    stream = _Stream(
        "http://localhost:8000/runs/run-1/events",
        ["id: 0", "event: run.started", 'data: {"seq":0}', ""],
    )

    def fake_stream(method: str, url: str, timeout: int) -> _Stream:
        seen.append(f"{method} {url}")
        return stream

    monkeypatch.setattr("httpx.stream", fake_stream)

    code = cli.cmd_tail("http://localhost:8000/", "run-1")

    assert code == 0
    assert stream.raise_called is True
    assert seen == ["GET http://localhost:8000/runs/run-1/events"]
    assert capsys.readouterr().out.strip() == '{"seq":0}'


def test_cmd_run_prints_operator_error_on_http_failure(monkeypatch, capsys) -> None:
    def fake_post(url: str, json: dict[str, object], timeout: int) -> _Response:
        return _Response({}, status_code=503, text='{"detail":"OPENAI_API_KEY missing"}')

    monkeypatch.setattr("httpx.post", fake_post)

    code = cli.cmd_run("http://localhost:8000", "hello")

    assert code == 1
    assert "HTTP 503" in capsys.readouterr().err


def test_cmd_tail_prints_operator_error_on_http_failure(monkeypatch, capsys) -> None:
    class _BrokenStream(_Stream):
        def raise_for_status(self) -> None:
            request = httpx.Request("GET", self.url)
            response = httpx.Response(404, request=request, text='{"detail":"run not found"}')
            raise httpx.HTTPStatusError("boom", request=request, response=response)

    def fake_stream(method: str, url: str, timeout: int) -> _BrokenStream:
        return _BrokenStream(url, [])

    monkeypatch.setattr("httpx.stream", fake_stream)

    code = cli.cmd_tail("http://localhost:8000", "missing")

    assert code == 1
    assert "HTTP 404" in capsys.readouterr().err


def test_cmd_replay_calls_admin_route(monkeypatch, capsys) -> None:
    """cmd_replay calls POST /admin/runs/{run_id}/replay and prints result."""
    calls: list[tuple] = []

    def fake_post(url: str, json: dict, timeout: int) -> _Response:
        calls.append((url, json))
        return _Response({"run_id": "run-1", "status": "DONE"})

    monkeypatch.setattr("httpx.post", fake_post)

    code = cli.cmd_replay("http://localhost:8000", "run-1", from_step=0)

    assert code == 0
    assert calls[0][0] == "http://localhost:8000/admin/runs/run-1/replay"
    assert calls[0][1]["mode"] == "live"
    out = capsys.readouterr().out.strip()
    assert json.loads(out)["run_id"] == "run-1"


def test_cmd_fork_calls_admin_route(monkeypatch, capsys) -> None:
    """cmd_fork calls POST /admin/runs/fork and prints result."""
    calls: list[tuple] = []

    def fake_post(url: str, json: dict, timeout: int) -> _Response:
        calls.append((url, json))
        return _Response({"run_id": "run-2", "status": "DONE"})

    monkeypatch.setattr("httpx.post", fake_post)

    code = cli.cmd_fork("http://localhost:8000", "run-1", from_step=2, new_run_id="run-2")

    assert code == 0
    assert calls[0][0] == "http://localhost:8000/admin/runs/fork"
    assert calls[0][1]["source_run_id"] == "run-1"
    out = capsys.readouterr().out.strip()
    assert json.loads(out)["run_id"] == "run-2"


def test_cmd_trace_calls_admin_route(monkeypatch, capsys) -> None:
    calls: list[str] = []

    def fake_post(url: str, timeout: int) -> _Response:
        calls.append(url)
        return _Response({"run_id": "run-1", "trace_uri": "file:.tmp/traces/run-1.jsonl"})

    monkeypatch.setattr("httpx.post", fake_post)

    code = cli.cmd_trace("http://localhost:8000", "run-1")

    assert code == 0
    assert calls == ["http://localhost:8000/admin/runs/run-1/trace"]
    out = capsys.readouterr().out.strip()
    assert json.loads(out)["trace_uri"].endswith("run-1.jsonl")


def test_cmd_replay_sends_from_node_idx_when_provided(monkeypatch) -> None:
    calls: list[tuple[str, dict[str, object]]] = []

    def fake_post(url: str, json: dict[str, object], timeout: int) -> _Response:
        calls.append((url, json))
        return _Response({"run_id": "run-1", "status": "DONE"})

    monkeypatch.setattr("httpx.post", fake_post)
    code = cli.cmd_replay("http://localhost:8000", "run-1", from_step=0, from_node=3)
    assert code == 0
    assert calls[0][1]["from_node_idx"] == 3


def test_cmd_fork_sends_from_node_idx_when_provided(monkeypatch) -> None:
    calls: list[tuple[str, dict[str, object]]] = []

    def fake_post(url: str, json: dict[str, object], timeout: int) -> _Response:
        calls.append((url, json))
        return _Response({"run_id": "run-2", "status": "DONE"})

    monkeypatch.setattr("httpx.post", fake_post)
    code = cli.cmd_fork("http://localhost:8000", "run-1", from_step=2, from_node=4)
    assert code == 0
    assert calls[0][1]["from_node_idx"] == 4
