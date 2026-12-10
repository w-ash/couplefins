import { cn } from "@/lib/cn";
import { STATE_LABELS } from "@/lib/work";

export type StateTone = "destructive" | "warning" | "primary" | "muted";

const TONES: Record<string, StateTone> = {
  late: "destructive",
  blocked: "warning",
  waiting: "warning",
  ready: "primary",
  underway: "primary",
  open: "primary",
  decided: "primary",
};

/** The color family of a state: late is coral, a wait is amber, work to do is teal. */
export function stateTone(state: string): StateTone {
  return TONES[state] ?? "muted";
}

const TONE_CLASSES: Record<StateTone, string> = {
  destructive: "bg-destructive-muted text-destructive-muted-foreground",
  warning: "bg-warning-muted text-warning-muted-foreground",
  primary: "bg-primary-muted text-primary-muted-foreground",
  muted: "bg-muted text-muted-foreground",
};

/** An item's computed state, in words. */
export function StatePill({ state }: { state: string }) {
  return (
    <span
      className={cn(
        "shrink-0 rounded-full px-2 py-px text-xs font-medium",
        TONE_CLASSES[stateTone(state)],
      )}
    >
      {STATE_LABELS[state] ?? state}
    </span>
  );
}
