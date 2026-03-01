"use client";
import { toast } from "sonner";
import { Play, GitFork, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useReplay, useFork } from "@/lib/api/hooks";

interface ReplayForkActionsProps {
  runId: string;
  fromStepIdx?: number;
}

export function ReplayForkActions({
  runId,
  fromStepIdx = 0,
}: ReplayForkActionsProps) {
  const replay = useReplay();
  const fork = useFork();

  const handleReplay = () => {
    replay.mutate(
      {
        runId,
        body: { run_id: runId, from_step_idx: fromStepIdx, mode: "freeze" },
      },
      {
        onSuccess: () => toast.success("Replay submitted"),
        onError: (e) =>
          toast.error(`Replay failed: ${e instanceof Error ? e.message : "Unknown error"}`),
      },
    );
  };

  const handleFork = () => {
    fork.mutate(
      {
        source_run_id: runId,
        from_step_idx: fromStepIdx,
      },
      {
        onSuccess: () => toast.success("Fork submitted"),
        onError: (e) =>
          toast.error(`Fork failed: ${e instanceof Error ? e.message : "Unknown error"}`),
      },
    );
  };

  return (
    <div className="flex gap-2">
      <Button
        size="sm"
        variant="outline"
        onClick={handleReplay}
        disabled={replay.isPending}
      >
        {replay.isPending ? (
          <Loader2 className="h-4 w-4 animate-spin mr-1" />
        ) : (
          <Play className="h-4 w-4 mr-1" />
        )}
        Replay
      </Button>
      <Button
        size="sm"
        variant="outline"
        onClick={handleFork}
        disabled={fork.isPending}
      >
        {fork.isPending ? (
          <Loader2 className="h-4 w-4 animate-spin mr-1" />
        ) : (
          <GitFork className="h-4 w-4 mr-1" />
        )}
        Fork
      </Button>
    </div>
  );
}
