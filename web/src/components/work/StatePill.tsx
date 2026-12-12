import { ToneBadge } from "@/components/ToneBadge";
import { stateTone } from "@/lib/tone";
import { stateLabel } from "@/lib/work";

/** An item's computed state, in words. */
export function StatePill({ state }: { state: string }) {
  return <ToneBadge tone={stateTone(state)}>{stateLabel(state)}</ToneBadge>;
}
