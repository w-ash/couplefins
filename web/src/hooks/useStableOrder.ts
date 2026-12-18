import { useState } from "react";

/** The label of the button that applies the server's order. */
export const SORT_AGAIN = "Sort again";

/**
 * `held` with each new id put where the server's order puts it: after the id that
 * comes before it there, or first when none does.
 */
function withNew(held: string[], ids: string[]): string[] {
  const known = new Set(held);
  let next = held;
  ids.forEach((id, i) => {
    if (known.has(id)) return;
    const at = i === 0 ? 0 : next.indexOf(ids[i - 1]) + 1;
    next = [...next.slice(0, at), id, ...next.slice(at)];
    known.add(id);
  });
  return next;
}

/**
 * Keeps rows where they are shown while the server's order of them changes. A new row
 * goes where the server's order puts it among the rows shown; a row that leaves and
 * comes back takes its old place. `sortAgain` applies the server's order, and so does a
 * change of `resetKey` (the page's subject).
 */
export function useStableOrder<T>(
  rows: readonly T[],
  { id, resetKey = "" }: { id: (row: T) => string; resetKey?: string },
): {
  /** The rows in the order shown. */
  rows: T[];
  /** The server orders the rows otherwise. */
  stale: boolean;
  sortAgain: () => void;
} {
  const ids = rows.map(id);
  const [state, setState] = useState({ key: resetKey, held: ids });
  const held = state.key === resetKey ? withNew(state.held, ids) : ids;
  if (held !== state.held) setState({ key: resetKey, held });

  const byId = new Map(rows.map((row) => [id(row), row]));
  const shown = held.filter((h) => byId.has(h));
  return {
    rows: shown.map((h) => byId.get(h) as T),
    stale: shown.some((h, i) => h !== ids[i]),
    sortAgain: () => setState({ key: resetKey, held: ids }),
  };
}
