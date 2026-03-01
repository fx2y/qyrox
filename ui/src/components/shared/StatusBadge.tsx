/**
 * Dense status badge. Maps RunStatus to shadcn Badge variant.
 */
import { Badge } from "@/components/ui/badge";
import type { RunStatus } from "@/gen/api.schemas";

export function StatusBadge({ status }: { status: RunStatus }) {
  const variant =
    status === "DONE"
      ? "default"
      : status === "ERR"
        ? "destructive"
        : status === "RUNNING"
          ? "secondary"
          : "outline";
  return <Badge variant={variant}>{status}</Badge>;
}
