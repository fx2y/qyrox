import { Suspense } from "react";
import { RunScreen } from "@/features/runs/RunScreen";

interface Props {
  params: Promise<{ runId: string }>;
}

export default async function RunPage({ params }: Props) {
  const { runId } = await params;
  return (
    <Suspense>
      <RunScreen runId={runId} />
    </Suspense>
  );
}
