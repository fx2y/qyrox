/**
 * Integration tests: RunsScreen and RunScreen render with MSW.
 * No live API dependency — screens render deterministically via generated handlers.
 */
import { describe, it, expect, beforeAll, afterEach, afterAll } from "vitest";
import { render } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import React from "react";
import { server } from "./server";
import {
  getListRunsRunsGetMockHandler,
  getListRunsRunsGetResponseMock,
  getGetRunRunsRunIdGetMockHandler,
  getListStepsRunsRunIdStepsGetMockHandler,
  getAdminGetTraceContentAdminRunsRunIdTraceContentGetMockHandler,
} from "@/gen/api.msw";
import { RunStatus } from "@/gen/api.schemas";

beforeAll(() => server.listen({ onUnhandledRequest: "warn" }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

function wrapper({ children }: { children: React.ReactNode }) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return <QueryClientProvider client={qc}>{children}</QueryClientProvider>;
}

describe("RunsScreen MSW integration", () => {
  it("mounts without crashing with generated list mock", async () => {
    const mockData = getListRunsRunsGetResponseMock({
      items: [{ run_id: "run-abc-123", status: RunStatus.DONE }],
      next_cursor: null,
    });
    server.use(getListRunsRunsGetMockHandler(mockData));

    const { RunsScreen } = await import("@/features/runs/RunsScreen");
    const { container } = render(<RunsScreen />, { wrapper });
    expect(container).toBeTruthy();
  });

  it("MSW server intercepts /runs correctly", async () => {
    const data = getListRunsRunsGetResponseMock({ items: [], next_cursor: null });
    server.use(getListRunsRunsGetMockHandler(data));
    const res = await fetch("http://localhost:8000/runs");
    expect(res.ok).toBe(true);
    const json = (await res.json()) as { items: unknown[] };
    expect(Array.isArray(json.items)).toBe(true);
  });
});

describe("Run detail MSW integration", () => {
  it("mounts RunScreen without crashing", async () => {
    const runId = "run-detail-test";
    server.use(
      getGetRunRunsRunIdGetMockHandler({ run_id: runId, status: RunStatus.DONE }),
      getListStepsRunsRunIdStepsGetMockHandler({ run_id: runId, steps: [] }),
      getAdminGetTraceContentAdminRunsRunIdTraceContentGetMockHandler({
        run_id: runId,
        status: RunStatus.DONE,
        events: [],
      }),
    );

    const { RunScreen } = await import("@/features/runs/RunScreen");
    const { container } = render(<RunScreen runId={runId} />, { wrapper });
    expect(container).toBeTruthy();
  });

  it("MSW server intercepts /runs/:runId correctly", async () => {
    const runId = "test-run";
    server.use(
      getGetRunRunsRunIdGetMockHandler({ run_id: runId, status: RunStatus.RUNNING }),
    );
    const res = await fetch(`http://localhost:8000/runs/${runId}`);
    expect(res.ok).toBe(true);
    const json = (await res.json()) as { run_id: string };
    expect(json.run_id).toBe(runId);
  });
});
