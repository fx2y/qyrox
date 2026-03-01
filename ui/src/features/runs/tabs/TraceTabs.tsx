"use client";
import { InspectorPanel } from "../inspector/InspectorPanel";
import { Empty } from "@/components/shared/Empty";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Badge } from "@/components/ui/badge";
import type { TraceViewEventsItem } from "@/gen/api.schemas";

/** Extracts tool_call events from trace events */
function extractToolEvents(events: TraceViewEventsItem[]) {
  return events.filter((ev) => {
    const t = typeof ev["type"] === "string" ? ev["type"] : "";
    return t.startsWith("tool.") || t.startsWith("mcp.");
  });
}

/** Extracts artifact events */
function extractArtifactEvents(events: TraceViewEventsItem[]) {
  return events.filter((ev) => {
    const t = typeof ev["type"] === "string" ? ev["type"] : "";
    return t.startsWith("artifact.") || t === "step.artifact";
  });
}

/** Extracts eval events */
function extractEvalEvents(events: TraceViewEventsItem[]) {
  return events.filter((ev) => {
    const t = typeof ev["type"] === "string" ? ev["type"] : "";
    return t.startsWith("eval.");
  });
}

interface TraceTabsProps {
  events: TraceViewEventsItem[];
  tab: "tools" | "artifacts" | "eval";
}

export function ToolsTab({ events }: { events: TraceViewEventsItem[] }) {
  const toolEvents = extractToolEvents(events);
  if (toolEvents.length === 0) {
    return <Empty title="No tool calls" hint="Run did not invoke any tools." />;
  }
  return (
    <ScrollArea className="h-full">
      <div className="divide-y">
        {toolEvents.map((ev, i) => (
          <div key={i} className="p-3">
            <div className="flex items-center gap-2 mb-2">
              <Badge variant="outline" className="text-xs">
                {typeof ev["type"] === "string" ? ev["type"] : "tool"}
              </Badge>
            </div>
            <InspectorPanel payload={ev["payload"]} />
          </div>
        ))}
      </div>
    </ScrollArea>
  );
}

export function ArtifactsTab({ events }: { events: TraceViewEventsItem[] }) {
  const artEvents = extractArtifactEvents(events);
  if (artEvents.length === 0) {
    return (
      <Empty title="No artifacts" hint="Run did not produce any artifacts." />
    );
  }
  return (
    <ScrollArea className="h-full">
      <div className="divide-y">
        {artEvents.map((ev, i) => (
          <div key={i} className="p-3">
            <div className="flex items-center gap-2 mb-2">
              <Badge variant="secondary" className="text-xs">
                {typeof ev["type"] === "string" ? ev["type"] : "artifact"}
              </Badge>
            </div>
            <InspectorPanel payload={ev["payload"]} />
          </div>
        ))}
      </div>
    </ScrollArea>
  );
}

export function EvalTab({ events }: { events: TraceViewEventsItem[] }) {
  const evalEvents = extractEvalEvents(events);
  if (evalEvents.length === 0) {
    return (
      <Empty title="No eval metrics" hint="Run did not record eval metrics." />
    );
  }
  return (
    <ScrollArea className="h-full">
      <div className="divide-y">
        {evalEvents.map((ev, i) => (
          <div key={i} className="p-3">
            <InspectorPanel payload={ev["payload"]} />
          </div>
        ))}
      </div>
    </ScrollArea>
  );
}

export function TraceTabs({ events, tab }: TraceTabsProps) {
  switch (tab) {
    case "tools":
      return <ToolsTab events={events} />;
    case "artifacts":
      return <ArtifactsTab events={events} />;
    case "eval":
      return <EvalTab events={events} />;
  }
}
