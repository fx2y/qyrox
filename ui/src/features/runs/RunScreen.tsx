"use client";
import { useCallback } from "react";
import { useRouter, useSearchParams, usePathname } from "next/navigation";
import { Loader2, ArrowLeft } from "lucide-react";
import {
  ResizablePanelGroup,
  ResizablePanel,
  ResizableHandle,
} from "@/components/ui/resizable";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Button } from "@/components/ui/button";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { Empty } from "@/components/shared/Empty";
import { StepList } from "./StepList";
import { Timeline } from "./timeline/Timeline";
import { InspectorPanel } from "./inspector/InspectorPanel";
import { DiffPanel } from "./diff/DiffPanel";
import { ReplayForkActions } from "./actions/ReplayForkActions";
import { TraceTabs } from "./tabs/TraceTabs";
import { useRun, useSteps, useStep, useTraceContent } from "@/lib/api/hooks";
import { u, type RunTab } from "@/lib/url";
import type { TraceViewEventsItem } from "@/gen/api.schemas";

const TABS: { value: RunTab; label: string }[] = [
  { value: "overview", label: "Overview" },
  { value: "steps", label: "Steps" },
  { value: "tools", label: "Tools" },
  { value: "artifacts", label: "Artifacts" },
  { value: "eval", label: "Eval" },
  { value: "diff", label: "Diff" },
];

interface RunScreenProps {
  runId: string;
}

export function RunScreen({ runId }: RunScreenProps) {
  const router = useRouter();
  const pathname = usePathname();
  const sp = useSearchParams();

  const activeTab = u.tab(sp);
  const selectedStep = u.step(sp);

  const setParam = useCallback(
    (key: string, value: string | null) => {
      const params = new URLSearchParams(sp.toString());
      if (value === null) params.delete(key);
      else params.set(key, value);
      router.push(`${pathname}?${params.toString()}`);
    },
    [router, pathname, sp],
  );

  const { data: runData, isLoading: runLoading } = useRun(runId);
  const { data: stepsData } = useSteps(runId);
  const { data: stepData } = useStep(runId, selectedStep ?? -1);
  const { data: traceData } = useTraceContent(runId);
  const run =
    runData?.status === 200 ? runData.data : null;
  const steps =
    stepsData?.status === 200 ? stepsData.data.steps : [];
  const step =
    stepData?.status === 200 ? stepData.data : null;
  const trace =
    traceData?.status === 200 ? traceData.data : null;
  const events: TraceViewEventsItem[] = trace?.events ?? [];

  if (runLoading) {
    return (
      <div className="flex h-full items-center justify-center">
        <Loader2 className="animate-spin" />
      </div>
    );
  }

  if (!run) {
    return <Empty title="Run not found" hint={`No run with ID: ${runId}`} />;
  }

  return (
    <div className="flex flex-col h-screen">
      {/* Top bar */}
      <div className="flex items-center gap-3 px-4 py-3 border-b shrink-0">
        <Button
          variant="ghost"
          size="sm"
          onClick={() => router.push("/runs")}
        >
          <ArrowLeft className="h-4 w-4 mr-1" />
          Runs
        </Button>
        <span className="font-mono text-sm text-muted-foreground truncate">
          {runId}
        </span>
        <StatusBadge status={run.status} />
        <div className="ml-auto">
          <ReplayForkActions
            runId={runId}
            fromStepIdx={selectedStep ?? 0}
          />
        </div>
      </div>

      {/* Tab bar */}
      <Tabs
        value={activeTab}
        onValueChange={(v) => setParam("tab", v as RunTab)}
        className="flex flex-col flex-1 overflow-hidden"
      >
        <TabsList className="shrink-0 justify-start rounded-none border-b px-4 bg-transparent h-10">
          {TABS.map((t) => (
            <TabsTrigger
              key={t.value}
              value={t.value}
              className="text-xs data-[state=active]:border-b-2 data-[state=active]:border-primary rounded-none"
            >
              {t.label}
            </TabsTrigger>
          ))}
        </TabsList>

        {/* Overview tab */}
        <TabsContent value="overview" className="flex-1 overflow-auto p-4 m-0">
          <InspectorPanel payload={run} title="Run summary" />
        </TabsContent>

        {/* Steps tab - 3-pane layout */}
        <TabsContent
          value="steps"
          className="flex-1 overflow-hidden m-0"
        >
          <ResizablePanelGroup orientation="horizontal" className="h-full">
            {/* Left: step list */}
            <ResizablePanel defaultSize={22} minSize={15}>
              <StepList
                steps={steps}
                selectedIdx={selectedStep}
                onSelect={(idx) => setParam("step", String(idx))}
              />
            </ResizablePanel>
            <ResizableHandle />
            {/* Middle: event timeline */}
            <ResizablePanel defaultSize={48} minSize={25}>
              <Timeline
                events={events}
                onEventClick={(ev) =>
                  setParam("step", String(ev["step_idx"] ?? ""))
                }
              />
            </ResizablePanel>
            <ResizableHandle />
            {/* Right: inspector */}
            <ResizablePanel defaultSize={30} minSize={15}>
              <InspectorPanel
                payload={step ?? (selectedStep != null ? null : run)}
                title={
                  step
                    ? `Step #${step.step_idx} (${step.kind})`
                    : "Select a step"
                }
              />
            </ResizablePanel>
          </ResizablePanelGroup>
        </TabsContent>

        {/* Tools / Artifacts / Eval tabs */}
        {(["tools", "artifacts", "eval"] as const).map((tabKey) => (
          <TabsContent
            key={tabKey}
            value={tabKey}
            className="flex-1 overflow-hidden m-0"
          >
            <TraceTabs events={events} tab={tabKey} />
          </TabsContent>
        ))}

        {/* Diff tab */}
        <TabsContent value="diff" className="flex-1 overflow-hidden m-0">
          <DiffPanel
            a={null}
            b={run}
            labelA="Baseline (none)"
            labelB="Current"
          />
        </TabsContent>
      </Tabs>
    </div>
  );
}
