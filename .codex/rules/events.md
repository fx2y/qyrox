# EVENTS & SSE (C2B+)
Source of truth: append-only `event` table. Events written by DBOS steps; never projected from run/step rows.
Schema: `EventEnvelope(seq, type, ts, run_id, payload)`. Seq = `MAX(seq)+1` queried inside each step transaction.
Resume: seq-based via `Last-Event-ID` integer header (missing → -1). Poll drains until `run.status` in DONE|ERR.
SSE: `gen_events` reads from `EventRepo.fetch_events_after`; transport errors yielded as `stream.err` frames.
CLI: `httpx`-based. Operator errors → stderr (exit 1). JSONL stream → stdout.

## Parallel policy (C2E.3)
Tool execution mode: **serial by default** (`_PARALLEL_MODE = "sequential"` in `infra/dbos/agents.py`).
Motivation: deterministic replay requires stable seq ordering. Out-of-order tool side effects break checkpoint→resume.
To enable parallel: add golden suite proving `parallel_ordered_events` produces identical seq ordering, then change `_PARALLEL_MODE`.
