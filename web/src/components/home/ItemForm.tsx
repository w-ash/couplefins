import { useState } from "react";
import { useCreateItem, useUpdateItem } from "@/api/generated/home/home";
import type {
  ItemFields,
  ItemFormOut,
  ItemStatus,
  ItemType,
} from "@/api/generated/model";
import { DialogForm } from "@/components/Dialog";
import { DisclosureButton } from "@/components/ExpandChevron";
import {
  FieldGroup,
  LabelOptions,
  NamedOptions,
  Select,
  TextField,
} from "@/components/form";
import { useHomeData } from "@/hooks/useHomeData";
import {
  DECIDER_LABELS,
  ITEM_DATE_FIELDS,
  NOT_RECORDED,
  PICK_LABELS,
  SETTABLE_STATUSES,
  STATUS_LABELS,
  settableStatuses,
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
  "miss_cost",
  "lead_time_days",
  "notes",
  "pick",
  "decided_by",
  "fallback_option_id",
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
  "miss_cost",
  "notes",
];
/** The form's fields, all as text; "" is none. */
type Draft = Record<FormField, string>;

/** An item's values as the form edits them: the record read's `form`, or an old item. */
export type ItemValues = { id: string } & Omit<
  ItemFormOut,
  "form_kind" | "parent_id" | "dates"
>;

/** A choice in one of the form's lists. */
export type Named = { id: string; name: string };

/** Values that start the draft in place of the item's own: an action's `defaults`. */
export type Defaults = Record<string, string | null>;

function draftOf(
  item: ItemValues | null,
  type: ItemType,
  readerId: string | null,
): Draft {
  const text = (v: string | number | null | undefined) =>
    v === null || v === undefined ? "" : String(v);
  return {
    title: item?.title ?? "",
    status: item?.status ?? "open",
    owner_person_id: item
      ? text(item.owner_person_id)
      : type === "project" || type === "decision"
        ? (readerId ?? "")
        : "",
    doer_party_id: text(item?.doer_party_id),
    waiting_on_party_id: text(item?.waiting_on_party_id),
    asked_on: text(item?.asked_on),
    expect_by: text(item?.expect_by),
    target: text(item?.target),
    firm_due: text(item?.firm_due),
    firm_due_set_by_party_id: text(item?.firm_due_set_by_party_id),
    miss_cost: text(item?.miss_cost),
    lead_time_days: text(item?.lead_time_days),
    notes: item?.notes ?? "",
    pick: item?.pick ?? (type === "decision" ? "one" : ""),
    decided_by: text(item?.decided_by),
    fallback_option_id: text(item?.fallback_option_id),
  };
}

/** A field's value as the API takes it. */
function sent(field: FormField, value: string): string | number | null {
  const v = value.trim();
  if (v === "") return field === "notes" ? "" : null;
  return field === "lead_time_days" ? Number(v) : v;
}

interface ItemFormProps {
  /** The item to change, or null to add one. */
  item: ItemValues | null;
  /** The new item's type and where it sits, when adding. */
  type?: ItemType;
  parentId?: string | null;
  /** A decision's own options, for its fallback. */
  options?: { id: string; title: string }[];
  onDone: () => void;
}

/** `ItemFormBody` with the parties and people of the whole-tracker read. */
export function ItemForm(props: ItemFormProps) {
  const { home, persons } = useHomeData();
  return (
    <ItemFormBody {...props} parties={home?.parties ?? []} persons={persons} />
  );
}

/**
 * Add or change an item, as the who-may-change-what table lets a person. `defaults`
 * start the draft, so a change they make is saved as one.
 */
export function ItemFormBody({
  item,
  type: newType = "task",
  parentId = null,
  options = [],
  defaults = {},
  parties,
  persons,
  onDone,
}: ItemFormProps & {
  defaults?: Defaults;
  parties: Named[];
  persons: Named[];
}) {
  // A new project or decision is the reader's unless changed.
  const readerId = useIdentityStore((s) => s.currentPersonId);
  const type = item?.type ?? newType;
  const original = draftOf(item, type, readerId);
  const [draft, setDraft] = useState<Draft>(() => ({
    ...original,
    ...Object.fromEntries(
      FIELDS.filter((f) => f in defaults).map((f) => [f, defaults[f] ?? ""]),
    ),
  }));
  const [why, setWhy] = useState("");
  const [more, setMore] = useState(() =>
    MORE_FIELDS.some((f) => draft[f] !== ""),
  );
  const saved = useSaved("home", onDone);
  const create = useCreateItem(saved);
  const update = useUpdateItem(saved);
  const mutation = item ? update : create;

  const changed = FIELDS.filter((f) => draft[f] !== original[f]);
  const movesDate =
    item !== null &&
    changed.some((f) => (ITEM_DATE_FIELDS as readonly string[]).includes(f));
  const canSave =
    draft.title.trim() !== "" &&
    (item === null || changed.length > 0) &&
    (!movesDate || why.trim() !== "");

  const set = (field: FormField) => (value: string) =>
    setDraft((d) => ({ ...d, [field]: value }));
  const owns = type === "project" || type === "decision";
  const allowed = settableStatuses(type, item === null);
  const settable: ItemStatus[] = allowed.includes(original.status as ItemStatus)
    ? allowed
    : [original.status as ItemStatus, ...allowed];

  function save() {
    if (item) {
      const changes: ItemFields = Object.fromEntries(
        changed.map((f) => [f, sent(f, draft[f])]),
      );
      const expect = Object.fromEntries(
        changed.map((f) => [f, original[f] === "" ? null : original[f]]),
      );
      update.mutate({
        itemId: item.id,
        data: {
          changes,
          expect,
          why: whyOrDefault(why, "Changed on the Home page"),
        },
      });
      return;
    }
    const fields: ItemFields = Object.fromEntries(
      FIELDS.filter((f) => !["title", "status"].includes(f) && draft[f].trim())
        .filter((f) => owns || f !== "owner_person_id")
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
      canSave={canSave}
      mutation={mutation}
      errorFallback="Could not save the item"
      submitLabel={
        item ? "Save changes" : `Add the ${TYPE_LABELS[type].toLowerCase()}`
      }
      onCancel={onDone}
    >
      <TextField label="Title" value={draft.title} onChange={set("title")} />
      <FieldGroup>
        <Select
          label="Status"
          value={draft.status}
          onChange={set("status")}
          disabled={!SETTABLE_STATUSES.includes(original.status as ItemStatus)}
        >
          <LabelOptions labels={STATUS_LABELS} keys={settable} />
        </Select>
        {owns ? (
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
            {original.decided_by === NOT_RECORDED && (
              <option value={NOT_RECORDED} disabled>
                {DECIDER_LABELS.not_recorded}
              </option>
            )}
          </Select>
          {item && (
            <Select
              label="Fallback"
              value={draft.fallback_option_id}
              onChange={set("fallback_option_id")}
            >
              <option value="">None</option>
              <NamedOptions records={options} />
            </Select>
          )}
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
              <TextField
                label="A miss costs"
                value={draft.miss_cost}
                onChange={set("miss_cost")}
              />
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
      <WhyField value={why} onChange={setWhy} needed={movesDate} />
    </DialogForm>
  );
}
