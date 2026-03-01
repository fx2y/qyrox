"""runtime.cli: operator CLI for run/tail/get/replay/fork.

Usage:
    python -m runtime.cli run     --url <base_url> --text <user_text>
    python -m runtime.cli tail    --url <base_url> --run-id <run_id>
    python -m runtime.cli get     --url <base_url> --run-id <run_id>
    python -m runtime.cli replay  --url <base_url> --run-id <run_id> [--from-step N] [--from-node N] [--mode live|freeze]
    python -m runtime.cli fork    --url <base_url> --source-run-id <id> --from-step N [--from-node N] [--new-run-id <id>]
    python -m runtime.cli trace   --url <base_url> --run-id <run_id>

All commands emit JSONL to stdout (one JSON object per line).
Operator errors go to stderr; never print request tracebacks.
"""

from __future__ import annotations

import argparse
import json
import sys


def _print_http_error(action: str, exc) -> int:
    response = exc.response
    detail = response.text.strip() or "<empty body>"
    print(
        f"error: {action} failed with HTTP {response.status_code}: {detail}",
        file=sys.stderr,
    )
    return 1


def _print_transport_error(action: str, exc) -> int:
    print(f"error: {action} failed: {exc}", file=sys.stderr)
    return 1


def cmd_run(base_url: str, user_text: str) -> int:
    """POST /runs then tail the resulting SSE event stream as JSONL."""
    import httpx

    url = base_url.rstrip("/")
    try:
        resp = httpx.post(f"{url}/runs", json={"user_text": user_text}, timeout=120)
        resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        return _print_http_error("POST /runs", exc)
    except httpx.RequestError as exc:
        return _print_transport_error("POST /runs", exc)
    body = resp.json()
    run_id = body.get("run_id") or body.get("id")  # run_id is canonical; "id" is legacy
    if not run_id:
        print("error: POST /runs response missing run_id", file=sys.stderr)
        return 1
    return cmd_tail(url, run_id)


def cmd_tail(base_url: str, run_id: str) -> int:
    """Stream SSE events from GET /runs/{run_id}/events and emit as JSONL."""
    import httpx

    url = base_url.rstrip("/")
    try:
        with httpx.stream("GET", f"{url}/runs/{run_id}/events", timeout=300) as stream:
            stream.raise_for_status()
            for line in stream.iter_lines():
                if line.startswith("data:"):
                    data = line[5:].strip()
                    if data:
                        print(data)
    except httpx.HTTPStatusError as exc:
        return _print_http_error(f"GET /runs/{run_id}/events", exc)
    except httpx.RequestError as exc:
        return _print_transport_error(f"GET /runs/{run_id}/events", exc)
    return 0


def cmd_get(base_url: str, run_id: str) -> int:
    """GET /admin/runs/{run_id} and print run state as JSON."""
    import httpx

    url = base_url.rstrip("/")
    try:
        resp = httpx.get(f"{url}/admin/runs/{run_id}", timeout=30)
        resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        return _print_http_error(f"GET /admin/runs/{run_id}", exc)
    except httpx.RequestError as exc:
        return _print_transport_error(f"GET /admin/runs/{run_id}", exc)
    print(json.dumps(resp.json()))
    return 0


def cmd_replay(
    base_url: str,
    run_id: str,
    from_step: int = 0,
    mode: str = "live",
    from_node: int | None = None,
) -> int:
    """POST /admin/runs/{run_id}/replay and emit result as JSONL."""
    import httpx

    url = base_url.rstrip("/")
    body: dict[str, object] = {"run_id": run_id, "from_step_idx": from_step, "mode": mode}
    if from_node is not None:
        body["from_node_idx"] = from_node
    try:
        resp = httpx.post(
            f"{url}/admin/runs/{run_id}/replay",
            json=body,
            timeout=120,
        )
        resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        return _print_http_error(f"POST /admin/runs/{run_id}/replay", exc)
    except httpx.RequestError as exc:
        return _print_transport_error(f"POST /admin/runs/{run_id}/replay", exc)
    print(json.dumps(resp.json()))
    return 0


def cmd_fork(
    base_url: str,
    source_run_id: str,
    from_step: int,
    new_run_id: str | None = None,
    from_node: int | None = None,
) -> int:
    """POST /admin/runs/fork and emit result as JSONL."""
    import httpx

    url = base_url.rstrip("/")
    body: dict = {"source_run_id": source_run_id, "from_step_idx": from_step}
    if new_run_id:
        body["new_run_id"] = new_run_id
    if from_node is not None:
        body["from_node_idx"] = from_node
    try:
        resp = httpx.post(f"{url}/admin/runs/fork", json=body, timeout=120)
        resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        return _print_http_error("POST /admin/runs/fork", exc)
    except httpx.RequestError as exc:
        return _print_transport_error("POST /admin/runs/fork", exc)
    print(json.dumps(resp.json()))
    return 0


def cmd_trace(base_url: str, run_id: str) -> int:
    """POST /admin/runs/{run_id}/trace and emit trace URI as JSON."""
    import httpx

    url = base_url.rstrip("/")
    try:
        resp = httpx.post(f"{url}/admin/runs/{run_id}/trace", timeout=120)
        resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        return _print_http_error(f"POST /admin/runs/{run_id}/trace", exc)
    except httpx.RequestError as exc:
        return _print_transport_error(f"POST /admin/runs/{run_id}/trace", exc)
    print(json.dumps(resp.json()))
    return 0


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="runtime.cli", description="Agent runtime CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_run = sub.add_parser("run", help="POST /runs and tail SSE events as JSONL")
    p_run.add_argument("--url", default="http://localhost:8000", help="API base URL")
    p_run.add_argument("--text", required=True, help="User text to send")

    p_tail = sub.add_parser("tail", help="Stream SSE events as JSONL")
    p_tail.add_argument("--url", default="http://localhost:8000", help="API base URL")
    p_tail.add_argument("--run-id", required=True, help="Run ID to tail")

    p_get = sub.add_parser("get", help="Get run state (live-state lookup)")
    p_get.add_argument("--url", default="http://localhost:8000", help="API base URL")
    p_get.add_argument("--run-id", required=True, help="Run ID")

    p_replay = sub.add_parser("replay", help="Replay run from step N (live or freeze mode)")
    p_replay.add_argument("--url", default="http://localhost:8000", help="API base URL")
    p_replay.add_argument("--run-id", required=True, help="Run ID to replay")
    p_replay.add_argument("--from-step", type=int, default=0, help="Step index to restart from")
    p_replay.add_argument("--from-node", type=int, default=None, help="Node index to restart from")
    p_replay.add_argument(
        "--mode",
        choices=["live", "freeze"],
        default="live",
        help="Replay mode: live permits external calls on cache miss; freeze forbids them.",
    )

    p_fork = sub.add_parser("fork", help="Fork run from step N into new run")
    p_fork.add_argument("--url", default="http://localhost:8000", help="API base URL")
    p_fork.add_argument("--source-run-id", required=True, help="Source run ID")
    p_fork.add_argument("--from-step", type=int, required=True, help="Step index to fork from")
    p_fork.add_argument("--from-node", type=int, default=None, help="Node index to fork from")
    p_fork.add_argument("--new-run-id", default=None, help="New run ID (auto-generated if omitted)")

    p_trace = sub.add_parser("trace", help="Export run trace as JSONL artifact")
    p_trace.add_argument("--url", default="http://localhost:8000", help="API base URL")
    p_trace.add_argument("--run-id", required=True, help="Run ID")

    args = parser.parse_args(argv)

    if args.cmd == "run":
        sys.exit(cmd_run(args.url, args.text))
    elif args.cmd == "tail":
        sys.exit(cmd_tail(args.url, args.run_id))
    elif args.cmd == "get":
        sys.exit(cmd_get(args.url, args.run_id))
    elif args.cmd == "replay":
        sys.exit(cmd_replay(args.url, args.run_id, args.from_step, args.mode, args.from_node))
    elif args.cmd == "fork":
        sys.exit(
            cmd_fork(args.url, args.source_run_id, args.from_step, args.new_run_id, args.from_node)
        )
    elif args.cmd == "trace":
        sys.exit(cmd_trace(args.url, args.run_id))


if __name__ == "__main__":
    main()
