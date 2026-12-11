import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  CircleHelp,
  type LucideIcon,
} from "lucide-react";
import { cn } from "@/lib/cn";
import { HEALTH_LABELS, stateLabel } from "@/lib/work";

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
      {stateLabel(state)}
    </span>
  );
}

const HEALTH: Record<string, { tone: StateTone; icon: LucideIcon }> = {
  late: { tone: "destructive", icon: AlertTriangle },
  at_risk: { tone: "warning", icon: AlertCircle },
  on_track: { tone: "primary", icon: CheckCircle2 },
  not_known: { tone: "muted", icon: CircleHelp },
};

/** A project's health: an icon and words in the state tones, never color alone. */
export function HealthPill({ health }: { health: string }) {
  const { tone, icon: Icon } = HEALTH[health] ?? HEALTH.not_known;
  return (
    <span
      className={cn(
        "inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-px text-xs font-medium",
        TONE_CLASSES[tone],
      )}
    >
      <Icon className="size-3.5" aria-hidden />
      {HEALTH_LABELS[health] ?? health}
    </span>
  );
}
