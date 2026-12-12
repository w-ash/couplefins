import type { HeldChangeResponse } from "@/api/generated/model";
import { useSettleChange } from "@/api/generated/work/work";
import { Button } from "@/components/Button";
import { FormError } from "@/components/form";
import { dotted, formatShortDate } from "@/lib/format";
import { useIdentityStore } from "@/lib/identity";
import { useSaved } from "@/lib/query-keys";
import { changeAuthor, changeWords, valueText } from "@/lib/work";

/**
 * The changes an agent asked for on an item and that wait on a person: what it asks
 * against what the field holds now, what it read when that differs, and who settles
 * it. The settler applies or refuses it here.
 */
export function HeldNotes({
  held,
  names,
}: {
  held: HeldChangeResponse[];
  names: Map<string, string>;
}) {
  const me = useIdentityStore((s) => s.currentPersonId);
  const settle = useSettleChange(useSaved("work"));
  if (held.length === 0) return null;
  return (
    <ul aria-label="Held changes" className="space-y-2">
      {held.map((change) => {
        const asks = changeWords(
          { ...change, old_value: change.current_value },
          names,
        );
        const stale =
          change.value_read !== null &&
          change.value_read !== change.current_value;
        const settler = change.for_person_id;
        return (
          <li
            key={change.id}
            className="space-y-1.5 rounded-lg border border-warning-border bg-warning-muted px-3 py-2 text-sm text-warning-muted-foreground"
          >
            <p>
              <span className="font-medium">{changeAuthor(change, names)}</span>{" "}
              asks for {asks ?? "a change"}
            </p>
            {stale && (
              <p>
                It read {valueText(change.field, change.value_read, names)}; it
                is now {valueText(change.field, change.current_value, names)}.
              </p>
            )}
            <p className="text-xs">
              {dotted(change.source, formatShortDate(change.at), change.why)}
            </p>
            {!settler || settler === me ? (
              <div className="flex gap-2">
                <Button
                  size="sm"
                  disabled={settle.isPending}
                  onClick={() =>
                    settle.mutate({
                      changeId: change.id,
                      data: { apply: true },
                    })
                  }
                >
                  Apply
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={settle.isPending}
                  onClick={() =>
                    settle.mutate({
                      changeId: change.id,
                      data: { apply: false },
                    })
                  }
                >
                  Refuse
                </Button>
              </div>
            ) : (
              <p className="text-xs font-medium">
                Held for {names.get(settler) ?? "the other"} to settle.
              </p>
            )}
          </li>
        );
      })}
      {settle.isError && (
        <li>
          <FormError error={settle.error} fallback="Could not settle it" />
        </li>
      )}
    </ul>
  );
}
