/**
 * Unit tests: reduceEvent — idempotency and dedup by seq.
 */
import { describe, it, expect } from "vitest";
import { reduceEvent, type RunEvent } from "@/features/runs/live/useRunEvents";

function ev(seq: number, type = "model.start"): RunEvent {
  return { seq, type, run_id: "run-1", ts: 0 };
}

describe("reduceEvent", () => {
  it("appends new event", () => {
    const result = reduceEvent([], ev(0));
    expect(result).toHaveLength(1);
  });

  it("deduplicates by seq", () => {
    const a = ev(1);
    const result = reduceEvent([a], ev(1));
    expect(result).toHaveLength(1);
  });

  it("preserves order", () => {
    const r0 = reduceEvent([], ev(0));
    const r1 = reduceEvent(r0, ev(1));
    const r2 = reduceEvent(r1, ev(2));
    expect(r2.map((e) => e["seq"])).toEqual([0, 1, 2]);
  });

  it("handles events without seq (no dedup)", () => {
    const noSeq: RunEvent = { type: "run.start", run_id: "r" };
    const r = reduceEvent([noSeq], noSeq);
    // No seq → cannot dedup → appends
    expect(r).toHaveLength(2);
  });

  it("does not mutate previous array", () => {
    const prev = [ev(0)];
    const result = reduceEvent(prev, ev(1));
    expect(prev).toHaveLength(1);
    expect(result).toHaveLength(2);
  });
});
