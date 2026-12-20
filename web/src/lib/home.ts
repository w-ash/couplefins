import type {
  ItemStatus,
  ItemType,
  PartyKind,
  Pick as PickKind,
} from "@/api/generated/model";

/** The statuses a new item may start at. */
export const STATUS_LABELS = {
  proposed: "Proposed",
  open: "Open",
  on_hold: "On hold",
} as const satisfies Partial<Record<ItemStatus, string>>;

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

/** `decided_by` values other than one person, as the item form names them. */
export const DECIDER_LABELS = {
  either: "Either of us",
  both: "Both of us",
};

export const PARTY_KIND_LABELS: Record<PartyKind, string> = {
  person: "Person",
  firm: "Firm",
  agency: "Agency",
  group: "Group",
  agent: "Agent",
  other: "Other",
};
