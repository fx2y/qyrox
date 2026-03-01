/**
 * Lane classifier for the step timeline.
 * Maps event.type prefix to a display lane for grouping + color.
 */
export type Lane = "model" | "token" | "tool" | "step" | "state" | "other";

const LANE_PREFIX_MAP: [string, Lane][] = [
  ["model.", "model"],
  ["token.", "token"],
  ["tool.", "tool"],
  ["mcp.", "tool"],
  ["step.", "step"],
  ["run.", "state"],
  ["node.", "step"],
];

export function classifyLane(eventType: string): Lane {
  for (const [prefix, lane] of LANE_PREFIX_MAP) {
    if (eventType.startsWith(prefix)) return lane;
  }
  return "other";
}

export const LANE_COLORS: Record<Lane, string> = {
  model: "bg-blue-500/15 text-blue-700 border-blue-200",
  token: "bg-purple-500/10 text-purple-700 border-purple-200",
  tool: "bg-amber-500/15 text-amber-700 border-amber-200",
  step: "bg-emerald-500/15 text-emerald-700 border-emerald-200",
  state: "bg-gray-500/10 text-gray-700 border-gray-200",
  other: "bg-muted text-muted-foreground border-border",
};

export const LANE_LABELS: Record<Lane, string> = {
  model: "Model",
  token: "Tokens",
  tool: "Tool",
  step: "Step",
  state: "State",
  other: "Other",
};
