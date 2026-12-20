import { useState } from "react";

interface Held {
  key: string;
  /** Every id shown or placed since the last reset, in the order shown. */
  ids: string[];
  /** The group each id is shown in. */
  groups: ReadonlyMap<string, string>;
}

/**
 * Where a row is put: in a group, before one of its rows, else last; before itself, in
 * its own spot.
 */
export interface Place {
  group: string;
  beforeId?: string;
}

/** `held` with the ids it lacks after it, in the server's order; `held` itself when it has them all. */
function withNew(held: string[], ids: string[]): string[] {
  const known = new Set(held);
  const added = ids.filter((id) => !known.has(id));
  return added.length ? [...held, ...added] : held;
}

function withPlaced(held: Held, rowIds: string[], to: Place): Held {
  const stays = (id: string) => !rowIds.includes(id);
  const ids = held.ids.filter(stays);
  const before = held.ids.indexOf(to.beforeId ?? "");
  const end = ids.reduce(
    (at, id, i) => (held.groups.get(id) === to.group ? i + 1 : at),
    0,
  );
  const at = before < 0 ? end : held.ids.slice(0, before).filter(stays).length;
  ids.splice(at, 0, ...rowIds);
  const groups = new Map(held.groups);
  for (const id of rowIds) groups.set(id, to.group);
  return { ...held, ids, groups };
}

/** Each id's group and the id before it there, as one key. */
function spots(ids: string[], groupOf: (id: string) => string) {
  const last = new Map<string, string>();
  return new Map(
    ids.map((id) => {
      const group = groupOf(id);
      const spot = `${group}\n${last.get(group) ?? ""}`;
      last.set(group, id);
      return [id, spot];
    }),
  );
}

const NO_GROUP = () => "";

/**
 * Keeps rows where they are shown while the server's order of them changes. A shown row
 * keeps its place and the group it was first shown in, and shows its new data there; a
 * row that leaves the server's rows leaves the screen, and takes its old place if it
 * comes back. New rows, from a next page or a live change, go after the held rows in
 * the server's order. `place` puts rows elsewhere at once, together, and one the server
 * has not sent yet takes that place when it comes. A change of `resetKey` applies the
 * server's order.
 */
export function useStableOrder<T>(
  rows: readonly T[],
  {
    id,
    resetKey = "",
    group = NO_GROUP,
  }: {
    id: (row: T) => string;
    resetKey?: string;
    /** The group a row is in, which a shown row keeps. */
    group?: (row: T) => string;
  },
): {
  /** The rows in the order shown. */
  rows: T[];
  /** The group a shown row is shown in, by its id. */
  groupOf: (rowId: string) => string;
  /** The server orders or groups the rows otherwise. */
  stale: boolean;
  place: (rowIds: string[], to: Place) => void;
} {
  const ids = rows.map(id);
  const [state, setState] = useState<Held | null>(null);
  let held =
    state?.key === resetKey
      ? state
      : { key: resetKey, ids: [], groups: new Map<string, string>() };
  const order = withNew(held.ids, ids);
  if (order !== held.ids) {
    const groups = new Map(held.groups);
    rows.forEach((row, i) => {
      if (!groups.has(ids[i])) groups.set(ids[i], group(row));
    });
    held = { key: resetKey, ids: order, groups };
  }
  if (held !== state) setState(held);

  const byId = new Map(rows.map((row, i) => [ids[i], row]));
  const shown = held.ids.filter((h) => byId.has(h));
  const groupOf = (rowId: string) => held.groups.get(rowId) ?? "";
  const here = spots(shown, groupOf);
  const there = spots(ids, (rowId) => group(byId.get(rowId) as T));
  return {
    rows: shown.map((h) => byId.get(h) as T),
    groupOf,
    stale: shown.some((h) => here.get(h) !== there.get(h)),
    place: (rowIds, to) => setState((s) => s && withPlaced(s, rowIds, to)),
  };
}
