"use client";
import { useCallback, useMemo } from "react";
import { useRouter, useSearchParams, usePathname } from "next/navigation";
import { Loader2 } from "lucide-react";
import { useRuns, type RunFilters } from "@/lib/api/hooks";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { Empty } from "@/components/shared/Empty";
import { VList } from "@/components/shared/VList";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import type { RunListItem, RunStatus } from "@/gen/api.schemas";

function fmtDur(ms: number | null | undefined): string {
  if (ms == null) return "—";
  if (ms < 1_000) return `${ms}ms`;
  return `${(ms / 1000).toFixed(1)}s`;
}

function fmtTs(ts: string | null | undefined): string {
  if (!ts) return "—";
  return new Date(ts).toLocaleString();
}

function RunRow({
  item,
  onClick,
}: {
  item: RunListItem;
  onClick: () => void;
}) {
  return (
    <div
      className="grid grid-cols-[2fr_1fr_1fr_1fr_1fr_1fr] gap-2 px-4 py-2 text-sm border-b border-border hover:bg-muted/50 cursor-pointer items-center"
      onClick={onClick}
      role="button"
      tabIndex={0}
      onKeyDown={(e) => e.key === "Enter" && onClick()}
    >
      <span className="font-mono text-xs truncate">{item.run_id}</span>
      <StatusBadge status={item.status} />
      <span className="text-muted-foreground">{fmtTs(item.created_at)}</span>
      <span className="text-muted-foreground">{fmtDur(item.duration_ms)}</span>
      <span className="text-muted-foreground text-xs">
        {item.last_step_kind ?? "—"}
      </span>
      <span className="text-muted-foreground text-xs">
        {item.last_step_idx != null ? `#${item.last_step_idx}` : "—"}
      </span>
    </div>
  );
}

function RunsHeader() {
  return (
    <div className="grid grid-cols-[2fr_1fr_1fr_1fr_1fr_1fr] gap-2 px-4 py-2 text-xs font-medium text-muted-foreground border-b bg-muted/30">
      <span>Run ID</span>
      <span>Status</span>
      <span>Started</span>
      <span>Duration</span>
      <span>Last Step</span>
      <span>Step #</span>
    </div>
  );
}

export function RunsScreen() {
  const router = useRouter();
  const pathname = usePathname();
  const sp = useSearchParams();

  const filters = useMemo((): RunFilters => {
    const statusRaw = sp.get("status");
    const base: RunFilters = { q: sp.get("q") ?? null, limit: 50 };
    if (statusRaw) base.status = [statusRaw as RunStatus];
    return base;
  }, [sp]);

  const { data, fetchNextPage, hasNextPage, isFetchingNextPage, isLoading, error } =
    useRuns(filters);

  const items = useMemo(
    () => data?.pages.flatMap((p) => (p.status === 200 ? p.data.items : [])) ?? [],
    [data],
  );

  const setFilter = useCallback(
    (key: string, value: string | null) => {
      const params = new URLSearchParams(sp.toString());
      if (value === null) {
        params.delete(key);
      } else {
        params.set(key, value);
      }
      router.push(`${pathname}?${params.toString()}`);
    },
    [router, pathname, sp],
  );

  const STATUS_FILTERS: RunStatus[] = ["PENDING", "RUNNING", "DONE", "ERR"];
  const activeStatus = sp.get("status") as RunStatus | null;

  if (error) {
    return (
      <Empty
        title="Failed to load runs"
        hint={error instanceof Error ? error.message : "Unknown error"}
      />
    );
  }

  return (
    <div className="flex flex-col h-full">
      {/* Filters bar */}
      <div className="flex gap-2 px-4 py-3 border-b items-center flex-wrap">
        <span className="text-xs font-medium text-muted-foreground mr-1">
          Status:
        </span>
        <Button
          size="sm"
          variant={activeStatus === null ? "default" : "outline"}
          onClick={() => setFilter("status", null)}
          className="h-7 text-xs"
        >
          All
        </Button>
        {STATUS_FILTERS.map((s) => (
          <Button
            key={s}
            size="sm"
            variant={activeStatus === s ? "default" : "outline"}
            onClick={() => setFilter("status", activeStatus === s ? null : s)}
            className="h-7 text-xs"
          >
            {s}
          </Button>
        ))}
        {items.length > 0 && (
          <Badge variant="outline" className="ml-auto text-xs">
            {items.length} loaded
          </Badge>
        )}
      </div>

      {/* Table header */}
      <RunsHeader />

      {/* List body */}
      {isLoading ? (
        <div className="flex-1 flex items-center justify-center">
          <Loader2 className="animate-spin" />
        </div>
      ) : items.length === 0 ? (
        <Empty
          title="No runs found"
          hint="Try adjusting filters or create your first run via the CLI."
        />
      ) : (
        <div className="flex-1 overflow-hidden">
          <VList
            items={items}
            rowH={44}
            render={(item) => (
              <RunRow
                item={item}
                onClick={() => router.push(`/runs/${item.run_id}`)}
              />
            )}
          />
        </div>
      )}

      {/* Load more */}
      {hasNextPage && (
        <div className="px-4 py-2 border-t flex justify-center">
          <Button
            variant="outline"
            size="sm"
            onClick={() => void fetchNextPage()}
            disabled={isFetchingNextPage}
          >
            {isFetchingNextPage ? (
              <Loader2 className="animate-spin mr-2 h-3 w-3" />
            ) : null}
            Load more
          </Button>
        </div>
      )}
    </div>
  );
}
