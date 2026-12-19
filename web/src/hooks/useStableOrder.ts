import { useState } from "react";
import { W } from "@/lib/home-words";

/** The label of the button that applies the server's order. */
export const SORT_AGAIN = W["sort_again.button"];

interface Held {
  key: string;
  /** Every id shown since the last reset, in the order shown. */
  ids: string[];
  /** The group each id was first shown in. */
  groups: Map<string, string>;
}

/** `held` with the ids it lacks after it, in the server's order; `held` itself when it has them all. */
function withNew(held: string[], ids: string[]): string[] {
  const known = new Set(held);
  const added = ids.filter((id) => !known.has(id));
  return added.length ? [...held, ...added] : held;
}

const NO_GROUP = () => "";

/**
 * Keeps rows where they are shown while the server's order of them changes. A shown row
 * keeps its place and the group it was first shown in, and shows its new data there; a
 * row that leaves the server's rows leaves the screen, and takes its old place if it
 * comes back. New rows, from a next page or a live change, go after the held rows in
 * the server's order. `sortAgain` applies the server's order, and so does a change of
 * `resetKey` (the page's subject).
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
  sortAgain: () => void;
} {
  const ids = rows.map(id);
  const fresh = (): Held => ({
    key: resetKey,
    ids,
    groups: new Map(rows.map((row, i) => [ids[i], group(row)])),
  });
  const [state, setState] = useState(fresh);
  let held = state.key === resetKey ? state : fresh();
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
  return {
    rows: shown.map((h) => byId.get(h) as T),
    groupOf,
    stale: shown.some(
      (h, i) => h !== ids[i] || groupOf(h) !== group(byId.get(h) as T),
    ),
    sortAgain: () => setState(fresh()),
  };
}
