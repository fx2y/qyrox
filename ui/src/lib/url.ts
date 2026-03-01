/**
 * URL = source-of-truth for tab + step + inspector mode.
 * Never use local state for these; use searchParams only.
 */
export type RunTab =
  | "overview"
  | "steps"
  | "tools"
  | "artifacts"
  | "eval"
  | "diff";

export const u = {
  tab: (sp: URLSearchParams): RunTab =>
    (sp.get("tab") as RunTab | null) ?? "overview",
  step: (sp: URLSearchParams): number | null => {
    const v = sp.get("step");
    return v !== null ? Number(v) : null;
  },
  mode: (sp: URLSearchParams): "rendered" | "raw" =>
    (sp.get("mode") as "rendered" | "raw" | null) ?? "rendered",
  cursor: (sp: URLSearchParams): string | undefined =>
    sp.get("cursor") ?? undefined,
};
