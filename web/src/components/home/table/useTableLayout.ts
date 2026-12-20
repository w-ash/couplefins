import { useCallback, useSyncExternalStore } from "react";
import type { ColumnOut, GroupOut } from "@/api/generated/model";
import { useStoredState } from "@/hooks/useStoredState";

export type Density = "compact" | "comfortable";

/** The person's own column choices; what they did not choose is the server's. */
export interface TableChoices {
  hidden: Record<string, boolean>;
  widths: Record<string, number>;
}

/** The widest a person can make a column. */
export const MAX_WIDTH = 480;
/** The title's width past which room goes to more columns before the title. */
const TITLE_CAP = 560;
/** The room a dropped column needs beyond its width before it returns. */
const RETURN_SPARE = 16;

const NO_CHOICES: TableChoices = { hidden: {}, widths: {} };
const NO_FOLDS: Record<string, boolean> = {};
const NONE_EXPANDED: string[] = [];

const isRecord = (v: unknown): v is Record<string, unknown> =>
  typeof v === "object" && v !== null && !Array.isArray(v);
const isChoices = (v: unknown): v is TableChoices =>
  isRecord(v) && isRecord(v.hidden) && isRecord(v.widths);
const isFolds = (v: unknown): v is Record<string, boolean> => isRecord(v);
const isIds = (v: unknown): v is string[] =>
  Array.isArray(v) && v.every((id) => typeof id === "string");
const isDensity = (v: unknown): v is Density =>
  v === "compact" || v === "comfortable";

/** A fold's stored key: the grouping and the group. */
const foldKey = (groupBy: string, group: string) => `${groupBy}:${group}`;

/** Whether a column is the lead (the mark) or the title, which the person cannot hide. */
export const isLead = (c: ColumnOut) => c.kind === "check";
export const isTitle = (c: ColumnOut) => c.kind === "title";

/** A width within the column's least and the most a person can set. */
export function clampWidth(column: ColumnOut, width: number): number {
  return Math.round(Math.max(column.min_width, Math.min(MAX_WIDTH, width)));
}

/** What the table shows at a pane width. */
export interface ColumnLayout {
  /** The columns shown, in the read's order. */
  shown: ColumnOut[];
  /** The columns the person or the read shows that have no room. */
  dropped: string[];
  /** Each shown column's width by key; the title's is what the others leave, at least its least. */
  widths: Record<string, number>;
}

/**
 * The columns a table shows in `avail` px, and their widths. Shown are the lead,
 * the title, and the person's choice of the rest, else the read's (a grouped column
 * hides). While the title lacks its least width, the lowest `drop_rank` drops (ties:
 * the rightmost; a null rank never drops), and one dropped before returns only with
 * room to spare. Room past the title's cap shows the read's hidden columns the person
 * has not set, in order, while each fits; the title takes the rest.
 */
export function layoutColumns(
  columns: ColumnOut[],
  {
    avail,
    choices,
    dropped: before,
  }: { avail: number; choices: TableChoices; dropped: readonly string[] },
): ColumnLayout {
  // The person's width, else the read's; the title's (null) comes from the fit.
  const width = (c: ColumnOut) => choices.widths[c.key] ?? c.width ?? 0;
  const set = (c: ColumnOut) => choices.hidden[c.key];
  const wanted = columns.filter(
    (c) =>
      isLead(c) ||
      isTitle(c) ||
      (set(c) === undefined ? !c.hidden && !c.grouped : !set(c)),
  );
  const need = columns.find(isTitle)?.min_width ?? 0;
  const dropped = new Set(
    before.filter((k) => wanted.some((c) => c.key === k)),
  );
  const fixed = () =>
    wanted.reduce(
      (sum, c) => sum + (isTitle(c) || dropped.has(c.key) ? 0 : width(c)),
      0,
    );

  // The last to drop is the first to return.
  const back = wanted
    .filter((c) => dropped.has(c.key))
    .sort((a, b) => (b.drop_rank ?? 0) - (a.drop_rank ?? 0));
  for (const column of back) {
    if (fixed() + width(column) + need + RETURN_SPARE > avail) break;
    dropped.delete(column.key);
  }
  while (fixed() + need > avail) {
    let next: ColumnOut | undefined;
    for (const c of wanted) {
      if (c.drop_rank === null || dropped.has(c.key)) continue;
      if (!next || c.drop_rank <= (next.drop_rank ?? 0)) next = c;
    }
    if (!next) break;
    dropped.add(next.key);
  }

  const shown = new Set(
    wanted.filter((c) => !dropped.has(c.key)).map((c) => c.key),
  );
  let used = fixed();
  if (dropped.size === 0) {
    for (const c of columns) {
      if (!c.hidden || c.grouped || set(c) !== undefined) continue;
      if (avail - used - width(c) < TITLE_CAP) continue;
      shown.add(c.key);
      used += width(c);
    }
  }
  const visible = columns.filter((c) => shown.has(c.key));
  return {
    shown: visible,
    dropped: wanted.filter((c) => dropped.has(c.key)).map((c) => c.key),
    widths: Object.fromEntries(
      visible.map((c) => [
        c.key,
        isTitle(c) ? Math.max(need, avail - used) : width(c),
      ]),
    ),
  };
}

/**
 * The table's stored layout for one kind of table: the person's columns and widths,
 * the folded groups, the projects that show their steps, and the row density shared by
 * every Home table.
 */
export function useTableLayout(kind: string) {
  const [choices, setChoices] = useStoredState(
    `couplefins:home:table:${kind}`,
    NO_CHOICES,
    { valid: isChoices },
  );
  const [folds, setFolds] = useStoredState(
    `couplefins:home:folds:${kind}`,
    NO_FOLDS,
    { valid: isFolds },
  );
  const [expanded, setExpanded] = useStoredState(
    `couplefins:home:expanded:${kind}`,
    NONE_EXPANDED,
    { valid: isIds },
  );
  const [density, setDensity] = useStoredState<Density>(
    "couplefins:home:density",
    "compact",
    { valid: isDensity },
  );

  /** Shows or hides a column by the person. */
  const setShown = useCallback(
    (column: ColumnOut, shown: boolean) =>
      setChoices((prev) => ({
        ...prev,
        hidden: { ...prev.hidden, [column.key]: !shown },
      })),
    [setChoices],
  );

  /** Sets a column's width by the person, clamped; null goes back to the server's. */
  const setWidth = useCallback(
    (column: ColumnOut, width: number | null) =>
      setChoices((prev) => {
        const widths = { ...prev.widths };
        if (width === null) delete widths[column.key];
        else widths[column.key] = clampWidth(column, width);
        return { ...prev, widths };
      }),
    [setChoices],
  );

  const isFolded = useCallback(
    (groupBy: string, group: GroupOut) =>
      folds[foldKey(groupBy, group.key)] ?? group.folded,
    [folds],
  );
  /** Folds or unfolds groups; a fold is kept only while it differs from the server's. */
  const setFolded = useCallback(
    (groupBy: string, groups: GroupOut[], folded: boolean) =>
      setFolds((prev) => {
        const next = { ...prev };
        for (const g of groups) {
          if (folded === g.folded) delete next[foldKey(groupBy, g.key)];
          else next[foldKey(groupBy, g.key)] = folded;
        }
        return next;
      }),
    [setFolds],
  );

  return {
    choices,
    density,
    setDensity,
    setShown,
    setWidth,
    /** The person hid a column. */
    someHidden: Object.values(choices.hidden).some(Boolean),
    /** The person chose a column or a width. */
    chosen:
      Object.keys(choices.hidden).length > 0 ||
      Object.keys(choices.widths).length > 0,
    reset: () => setChoices(NO_CHOICES),
    isFolded,
    setFolded,
    /** The ids of the rows that show the steps under them. */
    expanded,
    setExpanded,
  };
}

/** What each table shows, by its kind, for the Columns menu. */
const layoutByKind = new Map<string, ColumnLayout>();
const layoutListeners = new Map<string, Set<() => void>>();
const NO_LAYOUT: ColumnLayout = { shown: [], dropped: [], widths: {} };

/** Records what a table shows. */
export function publishLayout(kind: string, layout: ColumnLayout) {
  if (layoutByKind.get(kind) === layout) return;
  layoutByKind.set(kind, layout);
  for (const listener of layoutListeners.get(kind) ?? []) listener();
}

/** What the table of `kind` shows. */
export function useShownLayout(kind: string): ColumnLayout {
  const subscribe = useCallback(
    (onChange: () => void) => {
      const set = layoutListeners.get(kind) ?? new Set();
      layoutListeners.set(kind, set);
      set.add(onChange);
      return () => {
        set.delete(onChange);
      };
    },
    [kind],
  );
  return useSyncExternalStore(
    subscribe,
    () => layoutByKind.get(kind) ?? NO_LAYOUT,
  );
}
