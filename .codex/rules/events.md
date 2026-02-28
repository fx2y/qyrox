# EVENTS & SSE (C2B+)
Source of truth: append-only `event` table. Events written during execution; no projection from run/step rows.
Schema: `EventEnvelope(seq, type, ts, run_id, payload)`. No `payload_meta` field (C1 removed).
Resume: Seq-based via `Last-Event-ID` integer header (missing=-1). Poll drains until `run.status` in DONE|ERR.
SSE: `gen_events` reads from `EventRepo.fetch_events_after`; transport errors yielded as `stream.err` frames.
CLI: `httpx`-based. Operator errors -> stderr (exit 1). JSONL stream -> stdout.
