/**
 * Unit tests: laneClassifier — high-fanout; regressions here break timeline grouping.
 */
import { describe, it, expect } from "vitest";
import { classifyLane, type Lane } from "@/features/runs/timeline/laneClassifier";

const cases: [string, Lane][] = [
  ["model.start", "model"],
  ["model.end", "model"],
  ["token.delta", "token"],
  ["tool.call", "tool"],
  ["mcp.invoke", "tool"],
  ["step.start", "step"],
  ["node.start", "step"],
  ["run.start", "state"],
  ["run.done", "state"],
  ["run.err", "state"],
  ["custom.event", "other"],
  ["", "other"],
  ["unknown", "other"],
];

describe("classifyLane", () => {
  it.each(cases)("classifyLane(%s) → %s", (type, expected) => {
    expect(classifyLane(type)).toBe(expected);
  });
});
