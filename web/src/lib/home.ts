import type {
  DateKind,
  ItemStatus,
  ItemType,
  PartyKind,
  Pick as PickKind,
} from "@/api/generated/model";

export const STATUS_LABELS: Record<ItemStatus, string> = {
  proposed: "Proposed",
  open: "Open",
  on_hold: "On hold",
  done: "Done",
  dropped: "Dropped",
  decided: "Decided",
  final: "Final",
  merged: "Merged",
};

/** Statuses a person sets in the item form; the others come from a choice or a merge. */
export const SETTABLE_STATUSES: ItemStatus[] = [
  "proposed",
  "open",
  "on_hold",
  "done",
  "dropped",
];

/**
 * The statuses a person may give an item of this type in the form, as the server's
 * status moves allow: a new item starts Proposed, open, or on hold, and a decision or
 * option is never done (it settles with Choose, or is dropped).
 */
export function settableStatuses(type: ItemType, isNew: boolean): ItemStatus[] {
  const statuses = isNew ? SETTABLE_STATUSES.slice(0, 3) : SETTABLE_STATUSES;
  return type === "decision" || type === "option"
    ? statuses.filter((s) => s !== "done")
    : statuses;
}

export const TYPE_LABELS: Record<ItemType, string> = {
  project: "Project",
  task: "Task",
  decision: "Decision",
  option: "Option",
};

export const PICK_LABELS: Record<PickKind, string> = {
  one: "Pick one",
  any: "Pick any",
};

/** `decided_by` of an imported decided or final decision whose decider the old record does not name. Only the import sets it. */
export const NOT_RECORDED = "not_recorded";

/** `decided_by` values other than one person, as the item form names them. */
export const DECIDER_LABELS = {
  either: "Either of us",
  both: "Both of us",
  not_recorded: "Not recorded",
};

export const DATE_KIND_LABELS: Record<DateKind, string> = {
  start: "Start",
  finish: "Finish",
  booked: "Booked",
  started: "Started",
};

export const PARTY_KIND_LABELS: Record<PartyKind, string> = {
  person: "Person",
  firm: "Firm",
  agency: "Agency",
  group: "Group",
  agent: "Agent",
  other: "Other",
};

/** Item fields that hold a date: changing one is a date move and needs a why. */
export const ITEM_DATE_FIELDS = [
  "target",
  "firm_due",
  "expect_by",
  "asked_on",
] as const;
