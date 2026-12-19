import { createContext, useContext } from "react";
import { type Location, useNavigate } from "react-router";
import {
  getGetHomeRecordQueryKey,
  useGetHomeRecord,
} from "@/api/generated/home/home";
import type { LinkKind, ListKind, RecordKind } from "@/api/generated/model";
import { useIsMobile } from "@/hooks/useIsMobile";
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

/** Each list page's path under Home, by the kind of list it reads. */
export const LIST_PAGES: Record<ListKind, string> = {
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

/** The record a record page's path names, or null for any other path. */
export function linkOfPath(pathname: string): RecordLink | null {
  const [page, id, ...rest] = pathname
    .slice(HOME_ROOT.length + 1)
    .split("/")
    .filter(Boolean);
  const kind = (Object.keys(PAGE) as LinkKind[]).find((k) => PAGE[k] === page);
  return kind && id && rest.length === 0 ? { kind, id } : null;
}

/** The query key of the record read. */
export function recordKey(link: RecordLink) {
  return getGetHomeRecordQueryKey(READ_KIND[link.kind] ?? "tasks", link.id);
}

/** The record read for its panel or page. */
export function useRecord(link: RecordLink) {
  return useGetHomeRecord(READ_KIND[link.kind] ?? "tasks", link.id);
}

/**
 * The location state of a record: in the panel, the list under it and how many links
 * deep it is; and its Back's words, the page or record it was opened from. A location
 * with no list under it shows the record's page.
 */
export type HomeState = {
  background?: Location;
  depth?: number;
  backTitle?: string;
} | null;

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

/**
 * On the phone, how a link opens a record: its page, with no list under it, whose Back
 * reads `backTitle` (the page or record the link is on). Null elsewhere.
 */
export function useOpenPage(
  backTitle: string | undefined,
): ((link: RecordLink) => void) | null {
  const navigate = useNavigate();
  const phone = useIsMobile();
  if (!phone) return null;
  return (link) => {
    const path = recordPath(link);
    if (path) navigate(path, { state: { backTitle } satisfies HomeState });
  };
}

/** The words a record page's crumb starts with: the list the record belongs to. */
export function listWordKey(
  kind: LinkKind,
): "nav.projects" | "nav.people" | "nav.places" {
  if (kind === "party") return "nav.people";
  if (kind === "place") return "nav.places";
  return "nav.projects";
}
