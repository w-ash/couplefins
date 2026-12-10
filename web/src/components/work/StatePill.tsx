import { cn } from "@/lib/cn";
import { STATE_LABELS } from "@/lib/work";

const TONES: Record<string, string> = {
  late: "bg-destructive-muted text-destructive-muted-foreground",
  blocked: "bg-warning-muted text-warning-muted-foreground",
  waiting: "bg-warning-muted text-warning-muted-foreground",
  ready: "bg-primary-muted text-primary-muted-foreground",
  underway: "bg-primary-muted text-primary-muted-foreground",
  open: "bg-primary-muted text-primary-muted-foreground",
  decided: "bg-primary-muted text-primary-muted-foreground",
};

/** An item's computed state, in words. */
export function StatePill({ state }: { state: string }) {
  return (
    <span
      className={cn(
        "shrink-0 rounded-full px-2 py-px text-xs font-medium",
        TONES[state] ?? "bg-muted text-muted-foreground",
      )}
    >
      {STATE_LABELS[state] ?? state}
    </span>
  );
}
