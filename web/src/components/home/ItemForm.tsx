import { useState } from "react";
import { useCreateItem } from "@/api/generated/home/home";
import type { ItemFields, ItemStatus, ItemType } from "@/api/generated/model";
import { DialogForm } from "@/components/Dialog";
import { DisclosureButton } from "@/components/ExpandChevron";
import {
  FieldGroup,
  LabelOptions,
  NamedOptions,
  Select,
  TextField,
} from "@/components/form";
import {
  DECIDER_LABELS,
  PICK_LABELS,
  STATUS_LABELS,
  TYPE_LABELS,
} from "@/lib/home";
import { useIdentityStore } from "@/lib/identity";
import { useSaved } from "@/lib/query-keys";
import { WhyField, whyOrDefault } from "./WhyField";

const FIELDS = [
  "title",
  "status",
  "owner_person_id",
  "doer_party_id",
  "waiting_on_party_id",
  "asked_on",
  "expect_by",
  "target",
  "firm_due",
  "firm_due_set_by_party_id",
  "lead_time_days",
  "notes",
  "pick",
  "decided_by",
] as const;
type FormField = (typeof FIELDS)[number];
/** Fields the form keeps behind "More fields" until one of them holds a value. */
const MORE_FIELDS: readonly FormField[] = [
  "target",
  "lead_time_days",
  "waiting_on_party_id",
  "asked_on",
  "expect_by",
  "firm_due",
  "firm_due_set_by_party_id",
  "notes",
];
/** The form's fields, all as text; "" is none. */
type Draft = Record<FormField, string>;

/** A choice in one of the form's lists. */
export type Named = { id: string; name: string };

/** Values that start the draft: an action's `defaults`. */
type Defaults = Record<string, string | null>;

const owns = (type: ItemType) => type === "project" || type === "decision";

/** A new project or decision is the reader's unless changed. */
function draftOf(
  type: ItemType,
  readerId: string | null,
  defaults: Defaults,
): Draft {
  const own: Partial<Draft> = {
    status: "open",
    owner_person_id: owns(type) ? (readerId ?? "") : "",
    pick: type === "decision" ? "one" : "",
  };
  return Object.fromEntries(
    FIELDS.map((f) => [f, defaults[f] ?? own[f] ?? ""]),
  ) as Draft;
}

/** A field's value as the API takes it. */
function sent(field: FormField, value: string): string | number {
  const v = value.trim();
  return field === "lead_time_days" ? Number(v) : v;
}

/** Adds an item of a type under a parent, its draft started from `defaults`. */
export function ItemForm({
  type = "task",
  parentId = null,
  defaults = {},
  parties,
  persons,
  onDone,
}: {
  type?: ItemType;
  parentId?: string | null;
  defaults?: Defaults;
  parties: Named[];
  persons: Named[];
  onDone: () => void;
}) {
  const readerId = useIdentityStore((s) => s.currentPersonId);
  const [draft, setDraft] = useState(() => draftOf(type, readerId, defaults));
  const [why, setWhy] = useState("");
  const [more, setMore] = useState(() =>
    MORE_FIELDS.some((f) => draft[f] !== ""),
  );
  const create = useCreateItem(useSaved("home", onDone));

  const set = (field: FormField) => (value: string) =>
    setDraft((d) => ({ ...d, [field]: value }));

  function save() {
    const fields: ItemFields = Object.fromEntries(
      FIELDS.filter((f) => !["title", "status"].includes(f) && draft[f].trim())
        .filter((f) => owns(type) || f !== "owner_person_id")
        .map((f) => [f, sent(f, draft[f])]),
    );
    create.mutate({
      data: {
        type,
        title: draft.title.trim(),
        parent_id: parentId,
        status: draft.status as ItemStatus,
        fields,
        why: whyOrDefault(why, `Added a ${type} on the Home page`),
      },
    });
  }

  const partyOptions = (
    <>
      <option value="">No one</option>
      <NamedOptions records={parties} />
    </>
  );

  return (
    <DialogForm
      onSubmit={save}
      canSave={draft.title.trim() !== ""}
      mutation={create}
      errorFallback="Could not save the item"
      submitLabel={`Add the ${TYPE_LABELS[type].toLowerCase()}`}
      onCancel={onDone}
    >
      <TextField label="Title" value={draft.title} onChange={set("title")} />
      <FieldGroup>
        <Select label="Status" value={draft.status} onChange={set("status")}>
          <LabelOptions labels={STATUS_LABELS} />
        </Select>
        {owns(type) ? (
          <Select
            label="Owner"
            value={draft.owner_person_id}
            onChange={set("owner_person_id")}
          >
            <option value="">No owner yet</option>
            <NamedOptions records={persons} />
          </Select>
        ) : (
          <Select
            label="Doer"
            value={draft.doer_party_id}
            onChange={set("doer_party_id")}
          >
            {partyOptions}
          </Select>
        )}
      </FieldGroup>
      {type === "decision" && (
        <FieldGroup>
          <Select label="Pick" value={draft.pick} onChange={set("pick")}>
            <LabelOptions labels={PICK_LABELS} />
          </Select>
          <Select
            label="Who decides"
            value={draft.decided_by}
            onChange={set("decided_by")}
          >
            <option value="">{DECIDER_LABELS.either}</option>
            <option value="both">{DECIDER_LABELS.both}</option>
            <NamedOptions records={persons} />
          </Select>
        </FieldGroup>
      )}
      <div>
        <DisclosureButton expanded={more} onToggle={() => setMore(!more)}>
          More fields
        </DisclosureButton>
        {more && (
          <div className="mt-2 space-y-4">
            <FieldGroup title="Dates">
              <TextField
                label={type === "decision" ? "Decide by" : "Target"}
                hint={
                  type === "decision"
                    ? "Work that needs the choice sooner sets an earlier date."
                    : undefined
                }
                type="date"
                value={draft.target}
                onChange={set("target")}
              />
              <TextField
                label="Lead time (days)"
                type="number"
                min={0}
                value={draft.lead_time_days}
                onChange={set("lead_time_days")}
              />
            </FieldGroup>
            <FieldGroup title="Waiting on someone">
              <Select
                label="Waiting on"
                value={draft.waiting_on_party_id}
                onChange={set("waiting_on_party_id")}
              >
                {partyOptions}
              </Select>
              <TextField
                label="Asked on"
                type="date"
                value={draft.asked_on}
                onChange={set("asked_on")}
              />
              <TextField
                label="Expected by"
                type="date"
                value={draft.expect_by}
                onChange={set("expect_by")}
              />
            </FieldGroup>
            <FieldGroup title="Firm due (a date someone outside set)">
              <TextField
                label="Firm due"
                type="date"
                value={draft.firm_due}
                onChange={set("firm_due")}
              />
              <Select
                label="Set by"
                value={draft.firm_due_set_by_party_id}
                onChange={set("firm_due_set_by_party_id")}
              >
                {partyOptions}
              </Select>
            </FieldGroup>
            <TextField
              label="Notes"
              value={draft.notes}
              onChange={set("notes")}
              multiline
            />
          </div>
        )}
      </div>
      <WhyField value={why} onChange={setWhy} />
    </DialogForm>
  );
}
