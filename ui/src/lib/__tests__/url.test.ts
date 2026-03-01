/**
 * Unit tests: URL state parsers — edge cases for tab/step/mode/cursor.
 */
import { describe, it, expect } from "vitest";
import { u, type RunTab } from "@/lib/url";

function sp(params: Record<string, string>): URLSearchParams {
  return new URLSearchParams(params);
}

describe("u.tab", () => {
  it("defaults to overview when missing", () => {
    expect(u.tab(sp({}))).toBe("overview");
  });
  it("returns provided valid tab", () => {
    expect(u.tab(sp({ tab: "diff" }))).toBe("diff");
  });
  it("passes through unknown tabs (type-cast)", () => {
    // Callers guard types; parser is permissive at runtime
    const r = u.tab(sp({ tab: "bogus" }));
    expect(r).toBe("bogus");
  });
});

describe("u.step", () => {
  it("returns null when missing", () => {
    expect(u.step(sp({}))).toBeNull();
  });
  it("parses integer", () => {
    expect(u.step(sp({ step: "3" }))).toBe(3);
  });
  it("parses 0", () => {
    expect(u.step(sp({ step: "0" }))).toBe(0);
  });
  it("parses NaN on non-numeric (consumer must guard)", () => {
    expect(Number.isNaN(u.step(sp({ step: "abc" })))).toBe(true);
  });
});

describe("u.mode", () => {
  it("defaults to rendered", () => {
    expect(u.mode(sp({}))).toBe("rendered");
  });
  it("returns raw when set", () => {
    expect(u.mode(sp({ mode: "raw" }))).toBe("raw");
  });
});

describe("u.cursor", () => {
  it("returns undefined when absent", () => {
    expect(u.cursor(sp({}))).toBeUndefined();
  });
  it("returns string when present", () => {
    expect(u.cursor(sp({ cursor: "abc123" }))).toBe("abc123");
  });
});
