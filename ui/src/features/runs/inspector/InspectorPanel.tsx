"use client";
import { useState } from "react";
import { Copy } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import JsonView from "@uiw/react-json-view";

interface InspectorPanelProps {
  payload: unknown;
  title?: string;
}

export function InspectorPanel({ payload, title }: InspectorPanelProps) {
  const [mode, setMode] = useState<"rendered" | "raw">("rendered");

  const copyJSON = () => {
    void navigator.clipboard.writeText(JSON.stringify(payload, null, 2));
  };

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="flex items-center gap-2 px-3 py-2 border-b">
        <span className="text-xs font-medium flex-1 truncate">
          {title ?? "Inspector"}
        </span>
        <Button
          variant={mode === "rendered" ? "secondary" : "ghost"}
          size="sm"
          className="h-6 text-xs px-2"
          onClick={() => setMode("rendered")}
        >
          Rendered
        </Button>
        <Button
          variant={mode === "raw" ? "secondary" : "ghost"}
          size="sm"
          className="h-6 text-xs px-2"
          onClick={() => setMode("raw")}
        >
          Raw
        </Button>
        <Button
          variant="ghost"
          size="sm"
          className="h-6 w-6 p-0"
          onClick={copyJSON}
          title="Copy JSON"
        >
          <Copy className="h-3 w-3" />
        </Button>
      </div>

      <ScrollArea className="flex-1 p-2">
        {payload == null ? (
          <div className="text-xs text-muted-foreground p-2">No data</div>
        ) : mode === "rendered" ? (
          <JsonView value={payload as object} collapsed={2} />
        ) : (
          <pre className="text-xs font-mono whitespace-pre-wrap break-all">
            {JSON.stringify(payload, null, 2)}
          </pre>
        )}
      </ScrollArea>
    </div>
  );
}
