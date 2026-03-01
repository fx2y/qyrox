/**
 * Canonical query key factory. Never inline keys in components.
 * All mutations MUST invalidate via these keys.
 */
export const qk = {
  runs: (f: Record<string, unknown>) => ["runs", f] as const,
  run: (id: string) => ["run", id] as const,
  steps: (runId: string) => ["steps", runId] as const,
  step: (runId: string, stepIdx: number) =>
    ["step", runId, stepIdx] as const,
  events: (runId: string) => ["events", runId] as const,
  trace: (runId: string) => ["trace", runId] as const,
};
