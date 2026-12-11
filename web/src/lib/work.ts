import { type Query, useQueryClient } from "@tanstack/react-query";
import { useMemo } from "react";
import { ApiError } from "@/api/client";
import type {
  ChangeResponse,
  DateKind,
  ItemStatus,
  ItemType,
  PartyKind,
  TrackerResponse,
  WorkItemResponse,
} from "@/api/generated/model";
import { formatDate, formatShortDate } from "@/lib/format";

/** Every Work query's key starts with this path. */
const WORK_PATH = "/api/v1/work";

/** True for a query that reads the tracker; a `work` event refetches all of them. */
export function isWorkQuery(query: Query): boolean {
  const first = query.queryKey[0];
  return typeof first === "string" && first.startsWith(WORK_PATH);
}

/** Returns a function that refetches every Work query. */
export function useInvalidateWork(): () => void {
  const queryClient = useQueryClient();
  return () => {
    queryClient.invalidateQueries({ predicate: isWorkQuery });
  };
}

/** Mutation options that refetch every Work query, then call `onDone`. */
export function useWorkSaved(onDone: () => void) {
  const invalidate = useInvalidateWork();
  return {
    mutation: {
      onSuccess: () => {
        invalidate();
        onDone();
      },
    },
  };
}

const STATE_LABELS: Record<string, string> = {
  proposed: "Proposed",
  on_hold: "On hold",
  inactive: "Waits on a choice",
  blocked: "Blocked",
  waiting: "Waiting",
  ready: "Ready",
  underway: "Underway",
  late: "Late",
  open: "Open",
  decided: "Decided",
  final: "Final",
  not_started: "Not started",
  done: "Done",
  dropped: "Dropped",
  merged: "Merged",
};

/** An item's computed state in words; an unknown state as sent. */
export function stateLabel(state: string): string {
  return STATE_LABELS[state] ?? state;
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

/** Statuses a person sets in the item form; the others come from a choice or a merge. */
export const SETTABLE_STATUSES: ItemStatus[] = [
  "proposed",
  "open",
  "on_hold",
  "done",
  "dropped",
];

export const TYPE_LABELS: Record<ItemType, string> = {
  project: "Project",
  task: "Task",
  decision: "Decision",
  option: "Option",
};

export const HEALTH_LABELS: Record<string, string> = {
  on_track: "On track",
  at_risk: "At risk",
  late: "Late",
  not_known: "Not known",
};

/** What each flag means, in words: each says the status may be out of date. */
const FLAG_LABELS: Record<string, string> = {
  no_news: "no news for two weeks",
  not_confirmed: "a date passed and was not confirmed",
  waiting_overdue: "waiting longer than expected",
  started_unchosen: "work started under an option not chosen",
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

/** Who set a status, from what, and when: "Alice · email · Dec 3". */
export function statusText(status: {
  status_by: string | null;
  status_source: string | null;
  status_at: string | null;
}): string {
  return [
    status.status_by,
    status.status_source,
    status.status_at ? formatShortDate(status.status_at) : null,
  ]
    .filter(Boolean)
    .join(" · ");
}

/** The words for a stale status, or null when none of its flags says so. */
export function staleText(flags: readonly string[]): string | null {
  const words = flags.map((f) => FLAG_LABELS[f]).filter(Boolean);
  return words.length ? `May be out of date: ${words.join("; ")}` : null;
}

const REFUSAL_CODES = new Set(["VALIDATION_ERROR", "CONSTRAINT"]);

/** A refused write in plain words. A loop names no items, so no ref reaches the page. */
export function refusalText(error: unknown, fallback: string): string {
  if (error instanceof ApiError) {
    if (error.code === "LOOP") {
      return "That would make a loop: an item would end up waiting on itself, through its blockers or the items above it.";
    }
    if (REFUSAL_CODES.has(error.code)) return error.message;
  }
  return fallback;
}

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
  decided_by: "Decided by",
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
  if (value === null || value === "") return "none";
  if (field === "decided_by" && value === "both") return "both of us";
  if (field === "pick") return value === "any" ? "pick any" : "pick one";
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
