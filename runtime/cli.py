"""runtime.cli: minimal operator CLI for run/tail/replay.

Usage:
    python -m runtime.cli run  --url <base_url> --text <user_text>
    python -m runtime.cli tail --url <base_url> --run-id <run_id>
    python -m runtime.cli replay --fixture <jsonl_path>

All commands emit JSONL to stdout (one JSON object per line).
No new execution path: run delegates to POST /runs then tails the SSE route.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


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
    return cmd_tail(url, body["id"])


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


def cmd_replay(fixture_path: str) -> int:
    """Load JSONL fixture and re-emit each event; verify event ordering is stable."""
    p = Path(fixture_path)
    if not p.exists():
        print(f"error: fixture not found: {fixture_path}", file=sys.stderr)
        return 1

    events = [json.loads(line) for line in p.read_text().splitlines() if line.strip()]
    seqs = [e.get("seq") for e in events if "seq" in e]
    if seqs != sorted(seqs):
        print("error: fixture has non-monotonic seqs", file=sys.stderr)
        return 1

    for ev in events:
        print(json.dumps(ev))
    return 0


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="runtime.cli", description="Agent runtime CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_run = sub.add_parser("run", help="POST /runs and print result JSON")
    p_run.add_argument("--url", default="http://localhost:8000", help="API base URL")
    p_run.add_argument("--text", required=True, help="User text to send")

    p_tail = sub.add_parser("tail", help="Stream SSE events as JSONL")
    p_tail.add_argument("--url", default="http://localhost:8000", help="API base URL")
    p_tail.add_argument("--run-id", required=True, help="Run ID to tail")

    p_replay = sub.add_parser("replay", help="Replay JSONL fixture to stdout")
    p_replay.add_argument("--fixture", required=True, help="Path to .jsonl fixture")

    args = parser.parse_args(argv)

    if args.cmd == "run":
        sys.exit(cmd_run(args.url, args.text))
    elif args.cmd == "tail":
        sys.exit(cmd_tail(args.url, args.run_id))
    elif args.cmd == "replay":
        sys.exit(cmd_replay(args.fixture))


if __name__ == "__main__":
    main()
