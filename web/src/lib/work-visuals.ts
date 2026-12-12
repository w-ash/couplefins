/**
 * The Work views (map, decision tree, timeline, places, area trends) as pure data:
 * each function takes the tracker's own records and returns what a view draws.
 */

import dagre from "@dagrejs/dagre";
import type {
  DateKind,
  PlaceResponse,
  TrendPointResponse,
  WorkItemResponse,
} from "@/api/generated/model";
import { localISODate } from "@/lib/format";
import { isClosed, itemPath, type TrackerIndex } from "@/lib/work";

/** Statuses that make a link to the item a broken link. */
const GONE = new Set(["dropped", "merged"]);

export function dateOf(item: WorkItemResponse, kind: DateKind): string | null {
  return item.dates.find((d) => d.kind === kind)?.value ?? null;
}

/** The project an item sits under, through its parents; null for a project or loose item. */
export function projectIdOf(
  index: TrackerIndex,
  item: WorkItemResponse,
): string | null {
  let parent = item.parent_id ? index.items.get(item.parent_id) : undefined;
  while (parent && parent.type !== "project") {
    parent = parent.parent_id ? index.items.get(parent.parent_id) : undefined;
  }
  return parent?.id ?? null;
}

/** Where an item opens from a view: an option on its decision's page, the rest by `itemPath`. */
export function openPath(
  index: TrackerIndex,
  item: WorkItemResponse,
): string | null {
  if (item.type === "option" && item.parent_id) {
    return `/work/decisions/${item.parent_id}`;
  }
  return itemPath({ ...item, project_id: projectIdOf(index, item) });
}

// -- The map: items and their parent, option, and blocked-by links --

export type EdgeKind = "parent" | "option" | "blocker";

export interface MapEdge {
  from: string;
  to: string;
  kind: EdgeKind;
  /** A link to a Dropped or Merged item. */
  broken: boolean;
}

export interface MapGraph {
  items: WorkItemResponse[];
  edges: MapEdge[];
}

/** The links among the given items. A link to an item not given is left out. */
export function graphOf(
  items: WorkItemResponse[],
  index: TrackerIndex,
): MapGraph {
  const shown = new Set(items.map((i) => i.id));
  const edges: MapEdge[] = [];
  for (const item of items) {
    const parent = item.parent_id ? index.items.get(item.parent_id) : undefined;
    if (parent && shown.has(parent.id)) {
      edges.push({
        from: parent.id,
        to: item.id,
        kind: item.type === "option" ? "option" : "parent",
        // Closed work under a dropped option is expected; open work under it is stranded.
        broken: GONE.has(parent.status) && !isClosed(item),
      });
    }
    for (const id of item.blocker_ids) {
      const blocker = index.items.get(id);
      if (!blocker || !shown.has(id)) continue;
      edges.push({
        from: id,
        to: item.id,
        kind: "blocker",
        broken: GONE.has(blocker.status) || GONE.has(item.status),
      });
    }
  }
  return { items, edges };
}

/**
 * The items the map shows. With no project: all open work. With a project: the project
 * and its open work. Each adds the items it waits on and the items above every one, and a
 * project adds the open items its work holds up.
 */
export function mapItems(
  index: TrackerIndex,
  projectId?: string | null,
): WorkItemResponse[] {
  const all = [...index.items.values()];
  const project = projectId ? index.items.get(projectId) : undefined;
  const seeds = project
    ? [
        project,
        ...index
          .descendants(project.id)
          .map((d) => d.item)
          .filter((i) => !isClosed(i)),
      ]
    : all.filter((i) => !isClosed(i));
  const shown = new Map(seeds.map((i) => [i.id, i]));
  const add = (id: string | null) => {
    const item = id ? index.items.get(id) : undefined;
    if (item) shown.set(item.id, item);
  };
  for (const item of seeds) item.blocker_ids.forEach(add);
  if (project) {
    const ids = new Set(seeds.map((i) => i.id));
    for (const item of all) {
      if (!isClosed(item) && item.blocker_ids.some((b) => ids.has(b))) {
        add(item.id);
      }
    }
  }
  for (const item of [...shown.values()]) {
    let parent = item.parent_id;
    while (parent && !shown.has(parent)) {
      add(parent);
      parent = index.items.get(parent)?.parent_id ?? null;
    }
  }
  return [...shown.values()].sort((a, b) =>
    a.created_at.localeCompare(b.created_at),
  );
}

export interface WordsLink {
  item: WorkItemResponse;
  broken: boolean;
}

export interface WordsRow {
  item: WorkItemResponse;
  /** What the item waits on. */
  after: WordsLink[];
  /** What waits on the item. */
  holdsUp: WordsLink[];
}

/**
 * The map in words: each open item in scope (one project's work, or all open work) with
 * what it waits on and what waits on it. An item comes after the items it waits on, so
 * a chain reads down the list; otherwise the map's order holds.
 */
export function linksInWords(
  graph: MapGraph,
  index: TrackerIndex,
  projectId: string | null,
): WordsRow[] {
  const items = new Map(graph.items.map((i) => [i.id, i]));
  const rows = new Map<string, WordsRow>();
  for (const item of graph.items) {
    const outside =
      projectId &&
      item.id !== projectId &&
      projectIdOf(index, item) !== projectId;
    if (isClosed(item) || outside) continue;
    rows.set(item.id, { item, after: [], holdsUp: [] });
  }
  for (const edge of graph.edges) {
    if (edge.kind !== "blocker") continue;
    const from = items.get(edge.from);
    const to = items.get(edge.to);
    if (!from || !to) continue;
    rows.get(to.id)?.after.push({ item: from, broken: edge.broken });
    rows.get(from.id)?.holdsUp.push({ item: to, broken: edge.broken });
  }
  // The project itself is a row only for the links it has of its own.
  const project = projectId ? rows.get(projectId) : undefined;
  if (project && !project.after.length && !project.holdsUp.length) {
    rows.delete(project.item.id);
  }
  const ordered: WordsRow[] = [];
  const placed = new Set<string>();
  const place = (row: WordsRow) => {
    if (placed.has(row.item.id)) return;
    placed.add(row.item.id);
    for (const link of row.after) {
      const before = rows.get(link.item.id);
      if (before) place(before);
    }
    ordered.push(row);
  };
  rows.forEach(place);
  return ordered;
}

/** One decision, its options, and each option's work, whatever their status. */
export function decisionItems(
  index: TrackerIndex,
  decisionId: string,
): WorkItemResponse[] {
  const decision = index.items.get(decisionId);
  if (!decision) return [];
  return [decision, ...index.descendants(decision.id).map((d) => d.item)];
}

// -- Layout, by dagre --

const NODE_WIDTH = 156;
const CHARS_PER_LINE = 21;
const MAX_LINES = 3;
const LINE_HEIGHT = 16;
/** Padding, type label, gap, and the state pill around the title lines. */
const NODE_CHROME = 8 + 12 + 6 + 6 + 18 + 8;

/** A title in lines of at most `width` characters; the last line ends in "…" if cut. */
export function wrapTitle(
  title: string,
  width = CHARS_PER_LINE,
  maxLines = MAX_LINES,
): string[] {
  const lines: string[] = [];
  let line = "";
  for (const word of title.split(/\s+/).filter(Boolean)) {
    const next = line ? `${line} ${word}` : word;
    if (next.length <= width || !line) {
      line = next;
    } else {
      lines.push(line);
      line = word;
    }
  }
  if (line) lines.push(line);
  const kept = lines
    .slice(0, maxLines)
    .map((l) => (l.length > width ? `${l.slice(0, width - 1)}…` : l));
  if (lines.length > maxLines) {
    const last = kept[maxLines - 1];
    kept[maxLines - 1] =
      `${last.length >= width ? last.slice(0, width - 1) : last}…`;
  }
  return kept;
}

export interface PlacedNode {
  item: WorkItemResponse;
  lines: string[];
  /** Center. */
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface PlacedEdge extends MapEdge {
  points: { x: number; y: number }[];
}

interface GraphLayout {
  width: number;
  height: number;
  nodes: PlacedNode[];
  edges: PlacedEdge[];
}

/**
 * Lay the graph out in ranks: a parent before its work, a blocker before what waits on it.
 * Left to right ("LR") turns a project's many tasks into a column, which a phone scrolls
 * down; top to bottom ("TB") suits a small tree.
 */
export function layoutGraph(
  graph: MapGraph,
  direction: "LR" | "TB" = "LR",
): GraphLayout {
  const g = new dagre.graphlib.Graph({ multigraph: true });
  g.setGraph({
    rankdir: direction,
    nodesep: direction === "LR" ? 10 : 16,
    ranksep: direction === "LR" ? 36 : 40,
    marginx: 4,
    marginy: 4,
  });
  g.setDefaultEdgeLabel(() => ({}));
  const lines = new Map(graph.items.map((i) => [i.id, wrapTitle(i.title)]));
  for (const item of graph.items) {
    const n = lines.get(item.id)?.length ?? 1;
    g.setNode(item.id, {
      width: NODE_WIDTH,
      height: NODE_CHROME + n * LINE_HEIGHT,
    });
  }
  for (const edge of graph.edges) {
    g.setEdge(edge.from, edge.to, {}, edge.kind);
  }
  dagre.layout(g);
  const label = g.graph();
  return {
    width: Math.ceil(label.width ?? 0),
    height: Math.ceil(label.height ?? 0),
    nodes: graph.items.map((item) => {
      const node = g.node(item.id);
      return {
        item,
        lines: lines.get(item.id) ?? [],
        x: node.x ?? 0,
        y: node.y ?? 0,
        width: node.width,
        height: node.height,
      };
    }),
    edges: graph.edges.map((edge) => ({
      ...edge,
      points: g.edge(edge.from, edge.to, edge.kind).points ?? [],
    })),
  };
}

// -- The timeline: six weeks of dated work against the baseline --

export const TIMELINE_DAYS = 42;
const DAY_MS = 86_400_000;

function dayNumber(iso: string): number {
  const [y, m, d] = iso.split("-").map(Number);
  return Date.UTC(y, m - 1, d) / DAY_MS;
}

function isoOfDay(day: number): string {
  return new Date(day * DAY_MS).toISOString().slice(0, 10);
}

export interface DateMove {
  kind: "start" | "finish";
  baseline: string;
  now: string;
  /** Days later than the baseline; negative when earlier. */
  days: number;
}

export interface TimelineRow {
  item: WorkItemResponse;
  /** Days from the window's first day; either may fall outside the window. */
  from: number;
  to: number;
  /** A task with no length: start equals finish, or a finish and no start. */
  milestone: boolean;
  booked: number | null;
  moves: DateMove[];
  /** The baseline span, when a date moved. */
  baseline: { from: number; to: number } | null;
}

export interface Timeline {
  /** The Monday the window starts. */
  start: string;
  /** Each week's Monday. */
  weeks: string[];
  today: number;
  rows: TimelineRow[];
  /** Open tasks with no date at all: counted, not drawn. */
  undated: number;
  /** Open items dated only outside the window. */
  outside: number;
}

/** The local date of a timestamp, as `YYYY-MM-DD`. */
export function dayOf(timestamp: string): string {
  return localISODate(new Date(timestamp));
}

/** Six weeks from the Monday of `today`'s week; projects first, then by date. */
export function timelineOf(items: WorkItemResponse[], today: string): Timeline {
  const todayNumber = dayNumber(today);
  // Day 0 of the Unix epoch was a Thursday; Monday is 4 days on.
  const first = todayNumber - ((todayNumber - 4 + 7) % 7);
  const at = (iso: string) => dayNumber(iso) - first;
  const inWindow = (from: number, to: number) =>
    to >= 0 && from < TIMELINE_DAYS;
  const rows: TimelineRow[] = [];
  let undated = 0;
  let outside = 0;
  for (const item of items) {
    if (GONE.has(item.status)) continue;
    const start = dateOf(item, "start");
    const finish = dateOf(item, "finish");
    const begun = dateOf(item, "started") ?? start;
    const booked = dateOf(item, "booked");
    const span = [begun, finish, booked].filter((d): d is string => !!d);
    if (span.length === 0) {
      if (item.type === "task" && !isClosed(item) && item.state !== "inactive")
        undated += 1;
      continue;
    }
    const days = span.map(at);
    const from = Math.min(...days);
    const to = Math.max(...days);
    const moves: DateMove[] = [];
    for (const [kind, now, baseline] of [
      ["start", start, item.baseline_start],
      ["finish", finish, item.baseline_finish],
    ] as const) {
      if (now && baseline && now !== baseline) {
        moves.push({
          kind,
          baseline,
          now,
          days: dayNumber(now) - dayNumber(baseline),
        });
      }
    }
    const baseline = moves.length
      ? {
          from: at(
            item.baseline_start ?? begun ?? finish ?? (booked as string),
          ),
          to: at(item.baseline_finish ?? finish ?? begun ?? (booked as string)),
        }
      : null;
    if (
      !inWindow(from, to) &&
      !(baseline && inWindow(baseline.from, baseline.to))
    ) {
      if (!isClosed(item)) outside += 1;
      continue;
    }
    rows.push({
      item,
      from,
      to,
      milestone:
        item.type === "task" && !!finish && (!start || start === finish),
      booked: booked ? at(booked) : null,
      moves,
      baseline,
    });
  }
  const isProject = (row: TimelineRow) => (row.item.type === "project" ? 0 : 1);
  rows.sort(
    (a, b) => isProject(a) - isProject(b) || a.from - b.from || a.to - b.to,
  );
  return {
    start: isoOfDay(first),
    weeks: Array.from({ length: TIMELINE_DAYS / 7 }, (_, w) =>
      isoOfDay(first + w * 7),
    ),
    today: todayNumber - first,
    rows,
    undated,
    outside,
  };
}

// -- Places: each place's open items, by state --

/** The order states are listed in: what needs a look first. */
const STATE_ORDER = [
  "late",
  "blocked",
  "waiting",
  "underway",
  "ready",
  "open",
  "decided",
  "not_started",
  "on_hold",
  "inactive",
  "proposed",
];

export interface PlaceCard {
  place: PlaceResponse;
  partOf: string | null;
  /** Open items at the place, grouped by state; empty when the place is clear. */
  groups: { state: string; items: WorkItemResponse[] }[];
}

/** Every place, each under the place it is part of, with its open items by state. */
export function placesOf(
  places: PlaceResponse[],
  items: WorkItemResponse[],
): PlaceCard[] {
  const byId = new Map(places.map((p) => [p.id, p]));
  const sorted = [...places].sort((a, b) => a.name.localeCompare(b.name));
  const out: PlaceCard[] = [];
  const seen = new Set<string>();
  const visit = (place: PlaceResponse) => {
    if (seen.has(place.id)) return;
    seen.add(place.id);
    const open = items.filter(
      (i) => !isClosed(i) && i.place_ids.includes(place.id),
    );
    const states = [...new Set(open.map((i) => i.state))].sort(
      (a, b) => rank(a) - rank(b),
    );
    out.push({
      place,
      partOf: place.part_of_id
        ? (byId.get(place.part_of_id)?.name ?? null)
        : null,
      groups: states.map((state) => ({
        state,
        items: open.filter((i) => i.state === state),
      })),
    });
    for (const child of sorted) {
      if (child.part_of_id === place.id) visit(child);
    }
  };
  for (const place of sorted) {
    if (!place.part_of_id || !byId.has(place.part_of_id)) visit(place);
  }
  // A place inside a loop of part-of links has no root; list it anyway.
  sorted.forEach(visit);
  return out;
}

function rank(state: string): number {
  const at = STATE_ORDER.indexOf(state);
  return at === -1 ? STATE_ORDER.length : at;
}

// -- Area trends --

function money(value: string | null): number | null {
  return value === null ? null : Number(value);
}

/** How far the forecast sits over the budget, in percent; null with no budget. */
export function overPercent(point: TrendPointResponse): number | null {
  const budget = money(point.budget);
  const forecast = money(point.forecast);
  if (budget === null || forecast === null || budget <= 0) return null;
  return ((forecast - budget) / budget) * 100;
}

export interface TrendRow {
  asOf: string;
  budget: number | null;
  committed: number | null;
  forecast: number | null;
  /** 5% to 10% over budget. */
  over: [number, number] | null;
  /** More than 10% over budget, up to the chart's top. */
  wellOver: [number, number] | null;
}

interface TrendChart {
  rows: TrendRow[];
  domain: [number, number];
  /** Round values for the axis, from the domain's bottom to its top. */
  ticks: number[];
}

/** A round step near `raw`: 1, 2, 2.5, or 5 times a power of ten. */
function niceStep(raw: number): number {
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].find((m) => m * power >= raw) ?? 10;
  return step * power;
}

/** One chart row per snapshot date, with the two bands over the budget. */
export function trendChart(points: TrendPointResponse[]): TrendChart {
  const values = points
    .flatMap((p) => [p.budget, p.committed, p.forecast].map(money))
    .filter((v): v is number => v !== null);
  const budgets = points
    .map((p) => money(p.budget))
    .filter((v): v is number => v !== null);
  const top = Math.max(1, ...values, ...budgets.map((b) => b * 1.12));
  const bottom = Math.max(0, Math.min(top, ...values) * 0.9);
  const step = niceStep((top - bottom) / 5);
  const lo = Math.floor(bottom / step) * step;
  const hi = Math.ceil(top / step) * step;
  return {
    domain: [lo, hi],
    ticks: Array.from(
      { length: Math.round((hi - lo) / step) + 1 },
      (_, i) => lo + i * step,
    ),
    rows: points.map((p) => {
      const budget = money(p.budget);
      return {
        asOf: p.as_of,
        budget,
        committed: money(p.committed),
        forecast: money(p.forecast),
        over: budget === null ? null : [budget * 1.05, budget * 1.1],
        wellOver:
          budget === null ? null : [budget * 1.1, Math.max(hi, budget * 1.1)],
      };
    }),
  };
}
