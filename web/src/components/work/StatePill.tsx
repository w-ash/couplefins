import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  CircleHelp,
  type LucideIcon,
} from "lucide-react";
import { ToneBadge } from "@/components/ToneBadge";
import { stateTone, type Tone } from "@/lib/tone";
import { stateLabel } from "@/lib/work";

/** An item's computed state, in words. */
export function StatePill({ state }: { state: string }) {
  return <ToneBadge tone={stateTone(state)}>{stateLabel(state)}</ToneBadge>;
}

const HEALTH: Record<string, { tone: Tone; icon: LucideIcon; label: string }> =
  {
    late: { tone: "destructive", icon: AlertTriangle, label: "Late" },
    at_risk: { tone: "warning", icon: AlertCircle, label: "At risk" },
    on_track: { tone: "primary", icon: CheckCircle2, label: "On track" },
    not_known: { tone: "muted", icon: CircleHelp, label: "Not known" },
  };

/** A project's health: an icon and words in the state tones, never color alone. */
export function HealthPill({ health }: { health: string }) {
  const { tone, icon, label } = HEALTH[health] ?? HEALTH.not_known;
  return (
    <ToneBadge tone={tone} icon={icon}>
      {label}
    </ToneBadge>
  );
}
