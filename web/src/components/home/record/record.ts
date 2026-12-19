import { createContext, useContext } from "react";
import {
  getGetHomeRecordQueryKey,
  useGetHomeRecord,
} from "@/api/generated/home/home";
import type { LinkKind, ListKind, RecordKind } from "@/api/generated/model";
import { HOME_ROOT } from "@/lib/navigation";

/** A record as Home links to it. */
export type RecordLink = { kind: LinkKind; id: string };

const READ_KIND: Partial<Record<LinkKind, RecordKind>> = {
  task: "tasks",
  project: "projects",
  decision: "decisions",
  option: "options",
  party: "parties",
  place: "places",
  phase: "phases",
};

const PAGE: Partial<Record<LinkKind, string>> = {
  task: "tasks",
  project: "projects",
  decision: "decisions",
  party: "people",
  place: "places",
  phase: "phases",
};

/** A record's own link. */
export function linkOf(record: { type: string; id: string }): RecordLink {
  return { kind: record.type as LinkKind, id: record.id };
}

const LIST_PAGES: Record<ListKind, string> = {
  tasks: "tasks",
  projects: "projects",
  decisions: "decisions",
  parties: "people",
  places: "places",
  captures: "captures",
  review: "review",
};

/** A list page's path with its query, as a list's `more` names it. */
export function listPath(
  list: ListKind,
  query: Record<string, string>,
): string {
  return `${HOME_ROOT}/${LIST_PAGES[list]}?${new URLSearchParams(query)}`;
}

/** Whether a click is a plain left click, not one that opens a new tab or window. */
export function isPlainClick(e: {
  metaKey: boolean;
  ctrlKey: boolean;
  shiftKey: boolean;
  button: number;
}): boolean {
  return !(e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0);
}

/** The record page's path, or null for a link with no page (an option, a review group). */
export function recordPath(link: RecordLink): string | null {
  const page = PAGE[link.kind];
  return page ? `${HOME_ROOT}/${page}/${link.id}` : null;
}

/** The query key of the record read. */
export function recordKey(link: RecordLink) {
  return getGetHomeRecordQueryKey(READ_KIND[link.kind] ?? "tasks", link.id);
}

/** The record read for its panel or page. */
export function useRecord(link: RecordLink) {
  return useGetHomeRecord(READ_KIND[link.kind] ?? "tasks", link.id);
}

/** The location state of a record opened from a link in the panel: its Back's words. */
export type PanelState = { backTitle?: string } | null;

/**
 * How a link inside a record opens another record: in the panel, through the panel's
 * `onOpen`. Without it (a record page) a link navigates to the record's URL.
 */
export const OpenRecord = createContext<((link: RecordLink) => void) | null>(
  null,
);

export function useOpenRecord() {
  return useContext(OpenRecord);
}

/** The words a record page's crumb starts with: the list the record belongs to. */
export function listWordKey(
  kind: LinkKind,
): "nav.projects" | "nav.people" | "nav.places" {
  if (kind === "party") return "nav.people";
  if (kind === "place") return "nav.places";
  return "nav.projects";
}
