/**
 * SSE hook: opens EventSource to /runs/{runId}/events.
 * - Resumes via Last-Event-ID query param on reconnect.
 * - Appends typed events into qk.events cache.
 * - Selectively updates qk.steps cache when step.* events arrive.
 * - No buffering outside query cache; pure reducer pattern.
 */
"use client";
import { useEffect, useRef } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { qk } from "@/lib/qk";
import type { TraceViewEventsItem } from "@/gen/api.schemas";

const BASE = process.env["NEXT_PUBLIC_API_URL"] ?? "http://localhost:8000";

export type RunEvent = TraceViewEventsItem & {
  seq?: number;
  type?: string;
  run_id?: string;
  step_idx?: number;
};

/** Reduces a new event into the existing events array — dedup by seq. */
export function reduceEvent(
  prev: RunEvent[],
  incoming: RunEvent,
): RunEvent[] {
  const seq = incoming["seq"] as number | undefined;
  if (seq !== undefined && prev.some((e) => e["seq"] === seq)) return prev;
  return [...prev, incoming];
}

interface UseRunEventsOptions {
  /** Disable the hook (e.g. when run is terminal). */
  enabled?: boolean;
}

/**
 * Opens SSE stream for a run. Writes events into qk.events cache.
 * Components subscribe via useQuery(qk.events(runId)) — no prop drilling.
 */
export function useRunEvents(
  runId: string,
  { enabled = true }: UseRunEventsOptions = {},
): void {
  const qc = useQueryClient();
  const lastSeqRef = useRef<number>(-1);

  useEffect(() => {
    if (!enabled || !runId) return;

    // Seed empty events cache so consumers don't flash undefined.
    qc.setQueryData<RunEvent[]>(qk.events(runId), (prev) => prev ?? []);

    function connect() {
      const resumeParam =
        lastSeqRef.current >= 0
          ? `?last_event_id=${lastSeqRef.current}`
          : "";
      const es = new EventSource(
        `${BASE}/runs/${runId}/events${resumeParam}`,
      );

      es.onmessage = (msg: MessageEvent<string>) => {
        let event: RunEvent;
        try {
          event = JSON.parse(msg.data) as RunEvent;
        } catch {
          return;
        }

        const seq = event["seq"] as number | undefined;
        if (seq !== undefined) lastSeqRef.current = seq;

        // Write-through: append to events cache.
        qc.setQueryData<RunEvent[]>(qk.events(runId), (prev) =>
          reduceEvent(prev ?? [], event),
        );

        // Selectively invalidate steps cache on step-advancing events.
        const type = event["type"] as string | undefined;
        if (type?.startsWith("step.") || type?.startsWith("node.")) {
          void qc.invalidateQueries({ queryKey: qk.steps(runId) });
        }

        // Terminal event: stop reconnect loop.
        if (type === "run.done" || type === "run.err") {
          es.close();
          void qc.invalidateQueries({ queryKey: qk.run(runId) });
          void qc.invalidateQueries({ queryKey: qk.runs({}) });
        }
      };

      es.onerror = () => {
        es.close();
        // Exponential back-off is handled by browser; we just reopen.
        setTimeout(connect, 2_000);
      };

      return es;
    }

    const es = connect();

    return () => {
      es?.close();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [runId, enabled]);
}
