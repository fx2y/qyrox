"use client";
import { useState, useMemo } from "react";
import { diff } from "jsondiffpatch";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Empty } from "@/components/shared/Empty";

interface DiffPanelProps {
  a: unknown;
  b: unknown;
  labelA?: string;
  labelB?: string;
}

export function DiffPanel({
  a,
  b,
  labelA = "Baseline",
  labelB = "Current",
}: DiffPanelProps) {
  const [view, setView] = useState<"raw">("raw");

  const delta = useMemo(() => {
    try {
      return diff(a, b);
    } catch {
      return undefined;
    }
  }, [a, b]);

  const hasChanges = delta !== undefined;

  return (
    <div className="flex flex-col h-full">
      <div className="flex items-center gap-2 px-3 py-2 border-b text-xs">
        <span className="font-medium text-muted-foreground">{labelA}</span>
        <span className="text-muted-foreground">vs</span>
        <span className="font-medium text-muted-foreground">{labelB}</span>
      </div>

      <ScrollArea className="flex-1 p-2">
        {!hasChanges ? (
          <Empty title="No diff" hint="Both sides are identical." />
        ) : (
          <pre className="text-xs font-mono whitespace-pre-wrap break-all">
            {JSON.stringify(delta, null, 2)}
          </pre>
        )}
      </ScrollArea>
    </div>
  );
}
