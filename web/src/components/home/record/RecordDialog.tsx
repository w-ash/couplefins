import { useGetHomePickers } from "@/api/generated/home/home";
import type {
  ActionOut,
  ItemType,
  PickerChoiceOut,
  RecordResponse,
} from "@/api/generated/model";
import { DateForm } from "@/components/home/DateForm";
import { ChooseForm, SettleForm } from "@/components/home/DecisionForms";
import { ItemFormBody, type Named } from "@/components/home/ItemForm";
import { LinksFormBody } from "@/components/home/LinksForm";
import { PartyFormBody, PlaceForm } from "@/components/home/RecordForms";
import { InlineLoading } from "@/components/PageStates";
import { W } from "@/lib/home-words";

/** The pickers' choices as a form's list. */
const named = (choices: PickerChoiceOut[]): Named[] =>
  choices.map((c) => ({ id: c.value, name: c.label }));

/** Keys that add an item; the action's defaults say which. */
const ADDS = new Set(["add_step", "add_decision", "add_option", "add_task"]);

/**
 * The dialog body an action opens, from the record read: its `form`, `blockers`,
 * `blocker_choices`, `places` and `options`, with the choice lists of the pickers read.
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
  const pickers = useGetHomePickers({ query: { staleTime: 5 * 60_000 } });
  const decision = { id: record.id };
  if (action.key === "choose") {
    return (
      <ChooseForm
        decision={decision}
        options={record.options}
        chosen={picked}
        onDone={onDone}
      />
    );
  }
  if (action.key === "confirm" || action.key === "reopen_choice") {
    return (
      <SettleForm
        decision={decision}
        action={action.key === "confirm" ? "confirm" : "reopen"}
        onDone={onDone}
      />
    );
  }
  const form = record.form;
  if (action.key === "dates" && form?.form_kind === "item") {
    return (
      <DateForm
        item={{ id: record.id, dates: form.dates ?? [] }}
        onDone={onDone}
      />
    );
  }
  if (!pickers.data) {
    return <InlineLoading quiet label={W["state.loading_name"]} />;
  }
  const { parties, people, places } = pickers.data;
  const defaults = action.defaults ?? {};

  const changing = action.key === "change";
  if (action.key === "add_place" || (changing && form?.form_kind === "place")) {
    const place = changing && form?.form_kind === "place" ? form : null;
    return (
      <PlaceForm
        place={place}
        places={named(places).filter((p) => p.id !== place?.id)}
        partOfId={defaults.part_of_id}
        onDone={onDone}
      />
    );
  }
  if (changing && form?.form_kind === "party") {
    return (
      <PartyFormBody
        party={form}
        parties={named(parties)}
        persons={named(people)}
        onDone={onDone}
      />
    );
  }
  if (action.key === "links") {
    const placeIds = new Set(record.places.map((p) => p.link.id));
    return (
      <LinksFormBody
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
        placeChoices={places
          .filter((p) => !placeIds.has(p.value))
          .map((p) => ({ id: p.value, title: p.label }))}
        onDone={onDone}
      />
    );
  }
  const adding = ADDS.has(action.key);
  return (
    <ItemFormBody
      item={
        adding || form?.form_kind !== "item" ? null : { id: record.id, ...form }
      }
      type={(defaults.type as ItemType | null) ?? undefined}
      parentId={adding ? (defaults.parent_id ?? null) : null}
      options={record.options}
      defaults={defaults}
      parties={named(parties)}
      persons={named(people)}
      onDone={onDone}
    />
  );
}
