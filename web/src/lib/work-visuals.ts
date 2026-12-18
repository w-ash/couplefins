/**
 * The Work views (decision tree, places, area trends) as pure data:
 * each function takes the tracker's own records and returns what a view draws.
 */

import dagre from "@dagrejs/dagre";
import type {
  PlaceResponse,
  TrendPointResponse,
  WorkItemResponse,
} from "@/api/generated/model";
import { itemPath, type TrackerIndex } from "@/lib/work";

/** Statuses that make a link to the item a broken link. */
const GONE = new Set(["dropped", "merged"]);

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
        // Resolved work under a dropped option is expected; open work under it is stranded.
        broken: GONE.has(parent.status) && !item.resolved,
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

// -- Places: each place's open items, by state --

/** The order states are listed in: what needs a look first. */
const STATE_ORDER = [
  "late",
  "blocked",
  "waiting",
  "underway",
  "ready",
  "open",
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
      (i) => !i.resolved && i.place_ids.includes(place.id),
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
