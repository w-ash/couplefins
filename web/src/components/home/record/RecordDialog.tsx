import type { ActionOut, RecordResponse } from "@/api/generated/model";
import { ChooseForm, SettleForm } from "@/components/home/DecisionForms";
import { LinksForm } from "@/components/home/LinksForm";
import { NotLoaded } from "@/components/PageStates";
import { useHomePickers } from "@/hooks/useHomePickers";

/**
 * The dialog body an action of a record opens: a decision's choice and what settles it,
 * and the links, from the record read and the pickers' places.
 */
export function RecordDialog({
  record,
  action,
  picked,
  onDone,
}: {
  record: RecordResponse;
  action: ActionOut;
  picked: string[];
  onDone: () => void;
}) {
  const pickers = useHomePickers();
  if (action.key === "choose") {
    return (
      <ChooseForm
        decision={{ id: record.id }}
        options={record.options}
        chosen={picked}
        onDone={onDone}
      />
    );
  }
  if (action.key === "confirm" || action.key === "reopen_choice") {
    return (
      <SettleForm
        decision={{ id: record.id }}
        action={action.key === "confirm" ? "confirm" : "reopen"}
        onDone={onDone}
      />
    );
  }
  if (!pickers.data) return <NotLoaded inline />;
  const placeIds = new Set(record.places.map((p) => p.link.id));
  return (
    <LinksForm
      itemId={record.id}
      blockers={record.blockers.map((b) => ({
        id: b.record_id,
        blockerId: b.link.id,
        title: b.title,
      }))}
      places={record.places.map((p) => ({ id: p.link.id, title: p.title }))}
      blockerChoices={record.blocker_choices.map((c) => ({
        id: c.value,
        title: c.label,
      }))}
      placeChoices={pickers.data.places
        .filter((p) => !placeIds.has(p.value))
        .map((p) => ({ id: p.value, title: p.label }))}
      onDone={onDone}
    />
  );
}
