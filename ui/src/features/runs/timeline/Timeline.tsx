"use client";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { classifyLane, LANE_COLORS, LANE_LABELS, type Lane } from "./laneClassifier";
import type { TraceViewEventsItem } from "@/gen/api.schemas";

interface TimelineProps {
  events: TraceViewEventsItem[];
  onEventClick?: (ev: TraceViewEventsItem) => void;
}

function fmtTs(ts: unknown): string {
  if (typeof ts !== "number") return "—";
  return new Date(ts * 1000).toISOString().replace("T", " ").replace("Z", "");
}

export function Timeline({ events, onEventClick }: TimelineProps) {
  const [hiddenLanes, setHiddenLanes] = useState<Set<Lane>>(
    new Set<Lane>(["token"]),
  );

  const toggleLane = (lane: Lane) => {
    setHiddenLanes((prev) => {
      const next = new Set(prev);
      if (next.has(lane)) {
        next.delete(lane);
      } else {
        next.add(lane);
      }
      return next;
    });
  };

  const allLanes: Lane[] = ["model", "token", "tool", "step", "state", "other"];

  const visible = events.filter((ev) => {
    const type = typeof ev["type"] === "string" ? ev["type"] : "";
    const lane = classifyLane(type);
    return !hiddenLanes.has(lane);
  });

  return (
    <div className="flex flex-col h-full">
      {/* Lane toggles */}
      <div className="flex gap-1 flex-wrap px-3 py-2 border-b">
        {allLanes.map((lane) => (
          <Button
            key={lane}
            size="sm"
            variant={hiddenLanes.has(lane) ? "outline" : "secondary"}
            className={`h-6 text-xs px-2 ${!hiddenLanes.has(lane) ? LANE_COLORS[lane] : ""}`}
            onClick={() => toggleLane(lane)}
          >
            {LANE_LABELS[lane]}
          </Button>
        ))}
      </div>

      <ScrollArea className="flex-1">
        <div className="divide-y">
          {visible.length === 0 ? (
            <div className="px-4 py-6 text-sm text-muted-foreground text-center">
              No events
            </div>
          ) : (
            visible.map((ev, i) => {
              const type = typeof ev["type"] === "string" ? ev["type"] : "unknown";
              const lane = classifyLane(type);
              return (
                <div
                  key={i}
                  className={`flex items-start gap-2 px-3 py-2 text-xs cursor-pointer hover:bg-muted/40 ${LANE_COLORS[lane]} border-l-2`}
                  onClick={() => onEventClick?.(ev)}
                >
                  <span className="text-muted-foreground font-mono shrink-0">
                    {fmtTs(ev["ts"])}
                  </span>
                  <Badge
                    variant="outline"
                    className={`text-xs shrink-0 ${LANE_COLORS[lane]}`}
                  >
                    {type}
                  </Badge>
                  <span className="truncate text-muted-foreground">
                    {JSON.stringify(ev["payload"]).slice(0, 80)}
                  </span>
                </div>
              );
            })
          )}
        </div>
      </ScrollArea>
    </div>
  );
}
