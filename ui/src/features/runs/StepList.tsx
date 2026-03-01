"use client";
import { Badge } from "@/components/ui/badge";
import { VList } from "@/components/shared/VList";
import { Empty } from "@/components/shared/Empty";
import { ScrollArea } from "@/components/ui/scroll-area";
import type { StepView } from "@/gen/api.schemas";

interface StepListProps {
  steps: StepView[];
  selectedIdx: number | null;
  onSelect: (idx: number) => void;
}

function fmtKind(kind: string): string {
  return kind.replace(/_/g, " ");
}

const KIND_COLORS: Record<string, string> = {
  model_call: "bg-blue-500/15 text-blue-700",
  tool_call: "bg-amber-500/15 text-amber-700",
  mcp_call: "bg-amber-500/15 text-amber-700",
  code_exec: "bg-purple-500/15 text-purple-700",
  reduce: "bg-teal-500/15 text-teal-700",
  artifact: "bg-emerald-500/15 text-emerald-700",
  finalize: "bg-gray-500/15 text-gray-700",
  normalize: "bg-gray-500/10 text-gray-600",
};

function StepRow({
  step,
  isSelected,
  onClick,
}: {
  step: StepView;
  isSelected: boolean;
  onClick: () => void;
}) {
  const colorClass = KIND_COLORS[step.kind] ?? "bg-muted text-muted-foreground";
  return (
    <div
      className={`flex items-center gap-2 px-3 py-2 text-xs cursor-pointer border-b border-border hover:bg-muted/50 ${isSelected ? "bg-muted" : ""}`}
      onClick={onClick}
      role="button"
      tabIndex={0}
      onKeyDown={(e) => e.key === "Enter" && onClick()}
    >
      <span className="font-mono text-muted-foreground w-8 text-right shrink-0">
        #{step.step_idx}
      </span>
      <Badge className={`text-xs ${colorClass}`} variant="outline">
        {fmtKind(step.kind)}
      </Badge>
    </div>
  );
}

export function StepList({ steps, selectedIdx, onSelect }: StepListProps) {
  if (steps.length === 0) {
    return (
      <Empty title="No steps" hint="This run has no recorded steps yet." />
    );
  }

  return (
    <div className="h-full overflow-hidden">
      <VList
        items={steps}
        rowH={40}
        render={(step) => (
          <StepRow
            step={step}
            isSelected={step.step_idx === selectedIdx}
            onClick={() => onSelect(step.step_idx)}
          />
        )}
      />
    </div>
  );
}
