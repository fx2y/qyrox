/**
 * Unit tests: query key factory — keys must be unique across shapes.
 * Drift here causes stale-query bugs that are hard to diagnose.
 */
import { describe, it, expect } from "vitest";
import { qk } from "@/lib/qk";

describe("qk factory", () => {
  it("runs key includes filter shape", () => {
    const a = qk.runs({ status: ["DONE"] });
    const b = qk.runs({ status: ["RUNNING"] });
    expect(JSON.stringify(a)).not.toBe(JSON.stringify(b));
  });

  it("run key scoped to runId", () => {
    const a = qk.run("run-1");
    const b = qk.run("run-2");
    expect(a[1]).toBe("run-1");
    expect(b[1]).toBe("run-2");
    expect(a[0]).toBe(b[0]);
  });

  it("steps key differs from step key", () => {
    const a = qk.steps("run-1");
    const b = qk.step("run-1", 0);
    expect(a[0]).not.toBe(b[0]);
  });

  it("events key scoped to runId", () => {
    const a = qk.events("run-1");
    const b = qk.events("run-2");
    expect(a[1]).toBe("run-1");
    expect(a[0]).toBe(b[0]);
  });

  it("trace key scoped to runId", () => {
    const a = qk.trace("run-x");
    expect(a[1]).toBe("run-x");
  });

  it("all keys are readonly tuples (as const)", () => {
    const k = qk.run("x");
    // TypeScript as-const ensures literal type narrowing; runtime check: array
    expect(Array.isArray(k)).toBe(true);
  });
});
