import { useState } from "react";
import type {
  ItemFields,
  ItemStatus,
  ItemType,
  PartyResponse,
  Pick as PickKind,
  WorkItemResponse,
} from "@/api/generated/model";
import { useCreateItem, useUpdateItem } from "@/api/generated/work/work";
import { DisclosureButton } from "@/components/ExpandChevron";
import { cn } from "@/lib/cn";
import { baseInputClass, fieldLabelClass } from "@/lib/input-styles";
import {
  ITEM_DATE_FIELDS,
  SETTABLE_STATUSES,
  STATUS_LABELS,
  TYPE_LABELS,
  useWorkSaved,
} from "@/lib/work";
import {
  DateInput,
  FormActions,
  Group,
  NamedOptions,
  RefusalError,
  Select,
  TextField,
} from "./fields";
import { DATE_MOVE, WhyField, whyOrDefault } from "./WhyField";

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

function draftOf(
  item: WorkItemResponse | null,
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
  item: WorkItemResponse | null;
  /** The new item's type and where it sits, when adding. */
  type?: ItemType;
  parentId?: string | null;
  /** The person filling the form: a new project or decision is theirs unless changed. */
  readerId?: string | null;
  persons: { id: string; name: string }[];
  parties: PartyResponse[];
  /** A decision's own options, for its fallback. */
  options?: WorkItemResponse[];
  onDone: () => void;
}

/** Add or change an item, as the who-may-change-what table lets a person. */
export function ItemForm({
  item,
  type: newType = "task",
  parentId = null,
  readerId = null,
  persons,
  parties,
  options = [],
  onDone,
}: ItemFormProps) {
  const type = item?.type ?? newType;
  const original = draftOf(item, type, readerId);
  const [draft, setDraft] = useState<Draft>(original);
  const [why, setWhy] = useState("");
  const [more, setMore] = useState(() =>
    MORE_FIELDS.some((f) => original[f] !== ""),
  );
  const saved = useWorkSaved(onDone);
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
  const settable: ItemStatus[] = SETTABLE_STATUSES.includes(
    original.status as ItemStatus,
  )
    ? SETTABLE_STATUSES
    : [original.status as ItemStatus, ...SETTABLE_STATUSES];

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!canSave || mutation.isPending) return;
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
          why: whyOrDefault(why, "Changed on the Work page"),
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
        why: whyOrDefault(why, `Added a ${type} on the Work page`),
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
    <form onSubmit={handleSubmit} className="space-y-3">
      <TextField label="Title" value={draft.title} onChange={set("title")} />
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <Select
          label="Status"
          value={draft.status}
          onChange={set("status")}
          disabled={!SETTABLE_STATUSES.includes(original.status as ItemStatus)}
        >
          {settable.map((s) => (
            <option key={s} value={s}>
              {STATUS_LABELS[s]}
            </option>
          ))}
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
      </div>
      {type === "decision" && (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Select label="Pick" value={draft.pick} onChange={set("pick")}>
            {(["one", "any"] as PickKind[]).map((p) => (
              <option key={p} value={p}>
                {p === "one" ? "Pick one" : "Pick any"}
              </option>
            ))}
          </Select>
          <Select
            label="Who decides"
            value={draft.decided_by}
            onChange={set("decided_by")}
          >
            <option value="">Either of us</option>
            <option value="both">Both of us</option>
            <NamedOptions records={persons} />
          </Select>
          {item && (
            <Select
              label="Fallback"
              value={draft.fallback_option_id}
              onChange={set("fallback_option_id")}
            >
              <option value="">None</option>
              {options.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.title}
                </option>
              ))}
            </Select>
          )}
        </div>
      )}
      <div>
        <DisclosureButton expanded={more} onToggle={() => setMore(!more)}>
          More fields
        </DisclosureButton>
        {more && (
          <div className="mt-2 space-y-3">
            <Group title="Dates">
              <DateInput
                label="Target"
                value={draft.target}
                onChange={set("target")}
              />
              <TextField
                label="Lead time (days)"
                type="number"
                value={draft.lead_time_days}
                onChange={set("lead_time_days")}
              />
            </Group>
            <Group title="Waiting on someone">
              <Select
                label="Waiting on"
                value={draft.waiting_on_party_id}
                onChange={set("waiting_on_party_id")}
              >
                {partyOptions}
              </Select>
              <DateInput
                label="Asked on"
                value={draft.asked_on}
                onChange={set("asked_on")}
              />
              <DateInput
                label="Expected by"
                value={draft.expect_by}
                onChange={set("expect_by")}
              />
            </Group>
            <Group title="Firm due (a date someone outside set)">
              <DateInput
                label="Firm due"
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
            </Group>
            <label className={fieldLabelClass}>
              Notes
              <textarea
                value={draft.notes}
                onChange={(e) => set("notes")(e.target.value)}
                rows={2}
                className={cn("w-full", baseInputClass)}
              />
            </label>
          </div>
        )}
      </div>
      <WhyField
        value={why}
        onChange={setWhy}
        need={movesDate ? DATE_MOVE : undefined}
      />
      <RefusalError error={mutation.error} fallback="Could not save the item" />
      <FormActions
        onCancel={onDone}
        canSave={canSave}
        pending={mutation.isPending}
      >
        {item ? "Save changes" : `Add the ${TYPE_LABELS[type].toLowerCase()}`}
      </FormActions>
    </form>
  );
}
