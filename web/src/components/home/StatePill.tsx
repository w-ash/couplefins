import { ToneBadge } from "@/components/ToneBadge";
import { stateLabel } from "@/lib/home";
import { stateTone } from "@/lib/tone";

/** An item's computed state, in words. */
export function StatePill({ state }: { state: string }) {
  return <ToneBadge tone={stateTone(state)}>{stateLabel(state)}</ToneBadge>;
}
