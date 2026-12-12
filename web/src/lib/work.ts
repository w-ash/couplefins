import { useMemo } from "react";
import type {
  ChangeResponse,
  DateKind,
  ItemStatus,
  ItemType,
  PartyKind,
  Pick as PickKind,
  TrackerResponse,
  WorkItemResponse,
} from "@/api/generated/model";
import { dotted, formatDate } from "@/lib/format";

/** The link back to the Work page, above each page it opens. */
export const WORK_BACK = { to: "/work", label: "Work" };

/** Statuses that end an item. */
const CLOSED = new Set<ItemStatus>(["done", "dropped", "merged"]);

export function isClosed(item: WorkItemResponse): boolean {
  return CLOSED.has(item.status);
}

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

const STATE_LABELS: Record<string, string> = {
  ...STATUS_LABELS,
  inactive: "Waits on a choice",
  blocked: "Blocked",
  waiting: "Waiting",
  ready: "Ready",
  underway: "Underway",
  late: "Late",
  not_started: "Not started",
};

/** An item's computed state in words; an unknown state as sent. */
export function stateLabel(state: string): string {
  return STATE_LABELS[state] ?? state;
}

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

/** `decided_by` values other than one person: who may settle a decision, or not recorded. */
export const DECIDER_LABELS = {
  either: "Either of us",
  both: "Both of us",
  not_recorded: "Not recorded",
};

const SETTLED = new Set<string>(["decided", "final"]);

/**
 * The people who settled a decision since it was last open: the authors of the applied
 * status changes to Decided or Final at the top of its history (newest first).
 */
function settlers(history: ChangeResponse[]): Set<string> {
  const people = new Set<string>();
  for (const c of history) {
    if (c.field !== "status" || c.state !== "applied") continue;
    if (!SETTLED.has(c.new_value ?? "")) break;
    if (c.actor_kind === "person" && c.person_id) people.add(c.person_id);
  }
  return people;
}

/** Who decides a decision by its rule: "Either of us decides", "Bob decides". */
export function deciderRule(
  decision: WorkItemResponse,
  names: Map<string, string>,
): string {
  const rule = decision.decided_by;
  if (!rule || rule === NOT_RECORDED) return `${DECIDER_LABELS.either} decides`;
  if (rule === "both") return `${DECIDER_LABELS.both} decide`;
  return `${names.get(rule) ?? "One of us"} decides`;
}

/**
 * Who decides an open decision ("Either of us decides"), or who decided a decided or
 * final one ("Decided by Alice"), from its history; "Decider not recorded" when no
 * person's choice is on record, as for an imported decision. Null while the history
 * loads.
 */
export function deciderText(
  decision: WorkItemResponse,
  history: ChangeResponse[] | undefined,
  names: Map<string, string>,
): string | null {
  if (!SETTLED.has(decision.status)) return deciderRule(decision, names);
  if (!history) return null;
  const people = [...settlers(history)];
  if (people.length === 0) {
    return `Decider ${DECIDER_LABELS.not_recorded.toLowerCase()}`;
  }
  if (people.length > 1) {
    return `Decided by ${DECIDER_LABELS.both.toLowerCase()}`;
  }
  return `Decided by ${names.get(people[0]) ?? "one of us"}`;
}

/**
 * When a decided or final decision was settled, who chose it when one person did, and
 * whether `personId` settled it, from its history (newest first). No time when no
 * change on record settled it.
 */
export function settlement(
  history: ChangeResponse[] | undefined,
  personId: string | null,
): { at: string | null; chooser: string | null; byMe: boolean } {
  const latest = history?.find(
    (c) =>
      c.field === "status" &&
      c.state === "applied" &&
      SETTLED.has(c.new_value ?? ""),
  );
  const people = [...settlers(history ?? [])];
  return {
    at: latest?.at ?? null,
    chooser: people.length === 1 ? people[0] : null,
    byMe: personId !== null && people.includes(personId),
  };
}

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

/** Each party kind as a group heading, in the order the groups list. */
export const PARTY_KIND_GROUPS: Record<PartyKind, string> = {
  person: "People",
  firm: "Firms",
  agency: "Agencies",
  group: "Groups",
  agent: "Agents",
  other: "Other",
};

/** Item fields that hold a date: changing one is a date move and needs a why. */
export const ITEM_DATE_FIELDS = [
  "target",
  "firm_due",
  "expect_by",
  "asked_on",
] as const;

// -- The tracker, indexed --

export interface TrackerIndex {
  items: Map<string, WorkItemResponse>;
  children: (id: string) => WorkItemResponse[];
  /** Every item under `id`, depth first, with its depth below `id`. */
  descendants: (id: string) => { item: WorkItemResponse; depth: number }[];
  /** A display name for any id the tracker knows: an item, a party, or a place. */
  names: Map<string, string>;
  projects: WorkItemResponse[];
}

export function useTrackerIndex(
  tracker: TrackerResponse | undefined,
  persons: { id: string; name: string }[] = [],
): TrackerIndex {
  return useMemo(() => {
    const items = new Map((tracker?.items ?? []).map((i) => [i.id, i]));
    const byParent = new Map<string, WorkItemResponse[]>();
    for (const item of items.values()) {
      if (!item.parent_id) continue;
      const kids = byParent.get(item.parent_id) ?? [];
      kids.push(item);
      byParent.set(item.parent_id, kids);
    }
    for (const kids of byParent.values()) {
      kids.sort((a, b) => a.created_at.localeCompare(b.created_at));
    }
    const children = (id: string) => byParent.get(id) ?? [];
    const descendants = (id: string) => {
      const out: { item: WorkItemResponse; depth: number }[] = [];
      const walk = (parent: string, depth: number) => {
        for (const kid of children(parent)) {
          out.push({ item: kid, depth });
          walk(kid.id, depth + 1);
        }
      };
      walk(id, 0);
      return out;
    };
    const names = new Map<string, string>([
      ...persons.map((p) => [p.id, p.name] as const),
      ...(tracker?.parties ?? []).map((p) => [p.id, p.name] as const),
      ...(tracker?.places ?? []).map((p) => [p.id, p.name] as const),
      ...[...items.values()].map((i) => [i.id, i.title] as const),
    ]);
    const projects = [...items.values()]
      .filter((i) => i.type === "project" && i.status !== "merged")
      .sort((a, b) => a.title.localeCompare(b.title));
    return { items, children, descendants, names, projects };
  }, [tracker, persons]);
}

/** A dated fact for the page, or null when the date is unset. */
export function dated(label: string, value: string | null, source?: string) {
  if (!value) return null;
  return `${label} ${formatDate(value)}${source ? ` (${source})` : ""}`;
}

/** Everything known about an item, in short phrases. */
export function itemFacts(item: WorkItemResponse, index: TrackerIndex): string {
  const name = (id: string | null) => (id ? index.names.get(id) : undefined);
  return dotted(
    item.doer_party_id && `Done by ${name(item.doer_party_id)}`,
    item.waiting_on_party_id &&
      `Waiting on ${name(item.waiting_on_party_id)}${
        item.asked_on ? `, asked ${formatDate(item.asked_on)}` : ""
      }`,
    dated("Expected", item.expect_by),
    item.blocker_ids.length > 0 &&
      `Blocked by ${item.blocker_ids.map((b) => name(b) ?? "an item").join(", ")}`,
    item.place_ids.length > 0 &&
      `At ${item.place_ids.map((p) => name(p) ?? "a place").join(", ")}`,
    ...item.dates.map((d) =>
      dated(DATE_KIND_LABELS[d.kind], d.value, d.source),
    ),
    dated("Target", item.target),
    item.firm_due &&
      `Firm due ${formatDate(item.firm_due)}, set by ${name(
        item.firm_due_set_by_party_id,
      )}; a miss costs ${item.miss_cost}`,
    dated("Starts after", item.starts_after),
  );
}

// -- The change log, in words --

/** Fields the change log keeps that a page never shows: refs, and refs moved by a merge. */
const HIDDEN_FIELDS = new Set(["ref", "former_ids"]);

const FIELD_LABELS: Record<string, string> = {
  title: "Title",
  status: "Status",
  type: "Type",
  parent_id: "Under",
  owner_person_id: "Owner",
  doer_party_id: "Doer",
  waiting_on_party_id: "Waiting on",
  asked_on: "Asked on",
  expect_by: "Expected by",
  target: "Target",
  firm_due: "Firm due",
  firm_due_set_by_party_id: "Firm due set by",
  miss_cost: "A miss costs",
  lead_time_days: "Lead time (days)",
  area_key: "Area",
  shared_with: "Shared with",
  notes: "Notes",
  pick: "Pick",
  decided_by: "Who decides",
  outcome: "Outcome",
  fallback_option_id: "Fallback",
  merged_into_id: "Merged into",
  replaces_id: "Replaces",
  blocked_by: "Blocker",
  place: "Place",
  name: "Name",
  kind: "Kind",
  other_names: "Other names",
  member_of_id: "Member of",
  reach_by_id: "Reach through",
  trade: "Trade",
  license: "License",
  referred_by_id: "Referred by",
  person_id: "Person",
  part_of_id: "Part of",
};

function fieldLabel(field: string): string {
  if (FIELD_LABELS[field]) return FIELD_LABELS[field];
  const [kind, rest] = field.split(/_(.*)/);
  if (kind in DATE_KIND_LABELS) {
    const label = DATE_KIND_LABELS[kind as DateKind];
    if (!rest) return `${label} date`;
    if (rest === "source") return `${label} date source`;
    if (rest === "confirmed_on") return `${label} date confirmed`;
  }
  const words = field.replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

/** A stored value in words: names for ids, labels for statuses, dates as dates. */
export function valueText(
  field: string,
  value: string | null,
  names: Map<string, string>,
): string {
  if (field === "decided_by") {
    if (!value) return DECIDER_LABELS.either.toLowerCase();
    if (value === "both" || value === NOT_RECORDED) {
      return DECIDER_LABELS[value].toLowerCase();
    }
  }
  if (value === null || value === "") return "none";
  if (field === "pick") return PICK_LABELS[value as PickKind].toLowerCase();
  if (field === "status" && value in STATUS_LABELS) {
    return STATUS_LABELS[value as ItemStatus];
  }
  if (field === "type" && value in TYPE_LABELS) {
    return TYPE_LABELS[value as ItemType];
  }
  if (names.has(value)) return names.get(value) as string;
  if (ISO_DATE.test(value)) return formatDate(value);
  return value;
}

/**
 * One change in words: "Title: Old → New", or "Blocker added" for a link, whose values
 * are refs. Null for a field pages never show.
 */
export function changeWords(
  change: Pick<ChangeResponse, "field" | "old_value" | "new_value">,
  names: Map<string, string>,
): string | null {
  if (HIDDEN_FIELDS.has(change.field)) return null;
  // A new record lists every field; the empty ones say nothing.
  if (change.old_value === null && !change.new_value) return null;
  if (change.field === "blocked_by") {
    return change.new_value === null ? "Blocker removed" : "Blocker added";
  }
  const label = fieldLabel(change.field);
  const to = valueText(change.field, change.new_value, names);
  if (change.old_value === null) return `${label}: ${to}`;
  const from = valueText(change.field, change.old_value, names);
  return `${label}: ${from} → ${to}`;
}

/**
 * Who made a change: a person's name, else an agent's token name with the label the
 * agent declared for itself (not proof of who wrote), else the actor kind.
 */
export function changeAuthor(
  change: Pick<
    ChangeResponse,
    "person_id" | "token_name" | "agent_label" | "actor_kind"
  >,
  names: Map<string, string>,
): string {
  const person = change.person_id ? names.get(change.person_id) : undefined;
  if (person) return person;
  if (change.token_name && change.agent_label) {
    return `${change.token_name} (self-declared: ${change.agent_label})`;
  }
  return change.token_name ?? change.actor_kind;
}

/**
 * Where a change stands, when it did not simply apply: held for whom, undone, or
 * settled by whom and how. Null for an applied change.
 */
export function changeState(
  change: Pick<
    ChangeResponse,
    "state" | "for_person_id" | "settled_by_person_id" | "settled_outcome"
  >,
  names: Map<string, string>,
): string | null {
  const name = (id: string | null) => (id && names.get(id)) || "either of us";
  switch (change.state) {
    case "held":
      return `Held for ${name(change.for_person_id)}`;
    case "undone":
      return "Undone";
    case "settled":
      return `${change.settled_outcome === "refused" ? "Refused" : "Applied"} by ${name(change.settled_by_person_id)}`;
    default:
      return null;
  }
}

/** The id of an item's row on its project page, and the hash that opens the page there. */
export function itemRowId(id: string): string {
  return `item-${id}`;
}

/**
 * Where an item opens: a project or decision on its own page, other work at its row on its
 * project's page.
 */
export function itemPath(item: {
  id: string;
  type: ItemType;
  project_id?: string | null;
}): string | null {
  if (item.type === "project") return `/work/projects/${item.id}`;
  if (item.type === "decision") return `/work/decisions/${item.id}`;
  return item.project_id
    ? `/work/projects/${item.project_id}#${itemRowId(item.id)}`
    : null;
}
