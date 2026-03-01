/**
 * Thin typed adapters over Orval-generated hooks.
 * Maps qk factory to generated query keys. No inline fetch code.
 */
"use client";
import {
  useInfiniteQuery,
  useQuery,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query";
import { qk } from "@/lib/qk";
import {
  listRunsRunsGet,
  getRunRunsRunIdGet,
  listStepsRunsRunIdStepsGet,
  getStepDetailRunsRunIdStepsStepIdxGet,
  adminGetRunAdminRunsRunIdGet,
  adminReplayRunAdminRunsRunIdReplayPost,
  adminForkRunAdminRunsForkPost,
  adminGetTraceContentAdminRunsRunIdTraceContentGet,
} from "@/gen/api";
import type {
  ListRunsRunsGetParams,
  RunStatus,
  ReplayRequest,
  ForkRequest,
} from "@/gen/api.schemas";

export type RunFilters = {
  status?: RunStatus[];
  q?: string | null;
  limit?: number;
};

/** Paginated runs list with infinite scroll */
export function useRuns(filters: RunFilters) {
  return useInfiniteQuery({
    queryKey: qk.runs(filters as Record<string, unknown>),
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) => {
      const params: ListRunsRunsGetParams = {
        ...filters,
        cursor: pageParam ?? null,
      };
      return listRunsRunsGet(params);
    },
    getNextPageParam: (last) => {
      if (last.status !== 200) return undefined;
      return last.data.next_cursor ?? undefined;
    },
  });
}

/** Single run summary */
export function useRun(runId: string) {
  return useQuery({
    queryKey: qk.run(runId),
    queryFn: () => getRunRunsRunIdGet(runId),
  });
}

/** Steps list for a run */
export function useSteps(runId: string) {
  return useQuery({
    queryKey: qk.steps(runId),
    queryFn: () => listStepsRunsRunIdStepsGet(runId),
  });
}

/** Single step detail */
export function useStep(runId: string, stepIdx: number) {
  return useQuery({
    queryKey: qk.step(runId, stepIdx),
    queryFn: () => getStepDetailRunsRunIdStepsStepIdxGet(runId, stepIdx),
    enabled: stepIdx >= 0,
  });
}

/** Admin run detail (with trace URI) */
export function useAdminRun(runId: string) {
  return useQuery({
    queryKey: [...qk.run(runId), "admin"],
    queryFn: () => adminGetRunAdminRunsRunIdGet(runId),
  });
}

/** Inline trace content */
export function useTraceContent(runId: string) {
  return useQuery({
    queryKey: qk.trace(runId),
    queryFn: () =>
      adminGetTraceContentAdminRunsRunIdTraceContentGet(runId),
  });
}

/** Replay mutation – invalidates run + events after success */
export function useReplay() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      runId,
      body,
    }: {
      runId: string;
      body: ReplayRequest;
    }) =>
      adminReplayRunAdminRunsRunIdReplayPost(runId, body),
    onSuccess: (_data, { runId }) => {
      void qc.invalidateQueries({ queryKey: qk.run(runId) });
      void qc.invalidateQueries({ queryKey: qk.events(runId) });
    },
  });
}

/** Fork mutation – invalidates runs list after success */
export function useFork() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: ForkRequest) =>
      adminForkRunAdminRunsForkPost(body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["runs"] });
    },
  });
}
