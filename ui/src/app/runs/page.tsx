import { Suspense } from "react";
import { RunsScreen } from "@/features/runs/RunsScreen";

export default function RunsPage() {
  return (
    <Suspense>
      <RunsScreen />
    </Suspense>
  );
}
