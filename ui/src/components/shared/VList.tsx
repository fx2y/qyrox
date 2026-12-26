"use client";
import { useRef } from "react";
import { useVirtualizer } from "@tanstack/react-virtual";

interface VListProps<T> {
  items: T[];
  rowH: number;
  render: (item: T, index: number) => React.ReactNode;
  className?: string;
}

export function VList<T>({ items, rowH, render, className }: VListProps<T>) {
  const parentRef = useRef<HTMLDivElement>(null);
  // eslint-disable-next-line react-hooks/incompatible-library
  const v = useVirtualizer({
    count: items.length,
    getScrollElement: () => parentRef.current,
    estimateSize: () => rowH,
    overscan: 10,
  });

  return (
    <div
      ref={parentRef}
      className={`h-full overflow-auto ${className ?? ""}`}
    >
      <div
        style={{ height: v.getTotalSize(), position: "relative" }}
      >
        {v.getVirtualItems().map((vi) => (
          <div
            key={vi.key}
            style={{
              position: "absolute",
              top: 0,
              left: 0,
              width: "100%",
              transform: `translateY(${vi.start}px)`,
            }}
          >
            {render(items[vi.index] as T, vi.index)}
          </div>
        ))}
      </div>
    </div>
  );
}
