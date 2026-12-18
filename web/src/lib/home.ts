import { useMemo } from "react";
import type {
  DateKind,
  HomeResponse,
  ItemResponse,
  ItemStatus,
  ItemType,
  PartyKind,
  Pick as PickKind,
} from "@/api/generated/model";
import { HOME_ROOT } from "@/lib/navigation";

/** The link back to the Home overview, above each page it opens. */
export const HOME_BACK = { to: HOME_ROOT, label: "Home" };

/** Statuses that end an item. */
const CLOSED = new Set<ItemStatus>(["done", "dropped", "merged"]);

export function isClosed(item: { status: ItemStatus }): boolean {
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

// -- Home, indexed --

export interface HomeIndex {
  items: Map<string, ItemResponse>;
  children: (id: string) => ItemResponse[];
  /** Every item under `id`, depth first, with its depth below `id`. */
  descendants: (id: string) => { item: ItemResponse; depth: number }[];
  /** A display name for any id Home knows: an item, a party, or a place. */
  names: Map<string, string>;
  projects: ItemResponse[];
}

export function useHomeIndex(
  home: HomeResponse | undefined,
  persons: { id: string; name: string }[] = [],
): HomeIndex {
  return useMemo(() => {
    const items = new Map((home?.items ?? []).map((i) => [i.id, i]));
    const byParent = new Map<string, ItemResponse[]>();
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
      const out: { item: ItemResponse; depth: number }[] = [];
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
      ...(home?.parties ?? []).map((p) => [p.id, p.name] as const),
      ...(home?.places ?? []).map((p) => [p.id, p.name] as const),
      ...[...items.values()].map((i) => [i.id, i.title] as const),
    ]);
    const projects = [...items.values()]
      .filter((i) => i.type === "project" && i.status !== "merged")
      .sort((a, b) => a.title.localeCompare(b.title));
    return { items, children, descendants, names, projects };
  }, [home, persons]);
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
  if (item.type === "project") return `${HOME_ROOT}/projects/${item.id}`;
  if (item.type === "decision") return `${HOME_ROOT}/decisions/${item.id}`;
  return item.project_id
    ? `${HOME_ROOT}/projects/${item.project_id}#${itemRowId(item.id)}`
    : null;
}
