import type {
  GroupOut,
  OrderGroupBody,
  ReorderRequest,
  RowOut,
} from "@/api/generated/model";
import type { Place } from "@/hooks/useStableOrder";
import { W } from "@/lib/home-words";
import { rowTitle } from "./cells";

/** A group as drawn: its rows in the order shown, hidden while it is folded. */
export interface DrawnGroup {
  group: GroupOut;
  /** The group in words: a phase and priority, or a project. */
  name: string;
  rows: RowOut[];
  folded: boolean;
}

/** A list as drawn; `project` is the title of the one whose steps it shows alone. */
export interface DrawnList {
  groups: DrawnGroup[];
  project?: string;
}

/** One move: what the server is asked, where the row shows, and its new group in words. */
export interface Move {
  request: ReorderRequest;
  to: Place;
  into: string;
}

/** What Move up or Move down does: its line, the words said of it, and the move, if any. */
export interface Step {
  line: string;
  said: string;
  move: Move | null;
}

/** Whether two order groups are one. */
export function sameGroup(a: OrderGroupBody, b: OrderGroupBody): boolean {
  if (a.kind === "project" && b.kind === "project") {
    return a.phase_id === b.phase_id && a.priority === b.priority;
  }
  return a.kind === "step" && b.kind === "step" && a.parent_id === b.parent_id;
}

/** A move to the end of `group`, which a list shows under `key`. */
export function moveInto(
  group: OrderGroupBody,
  key: string,
  name: string,
): Move {
  return { request: { group }, to: { group: key }, into: name };
}

/** The row after `row` in its group that has a place in the order. */
function nextInOrder(rows: RowOut[], row: RowOut): RowOut | undefined {
  const at = rows.findIndex((r) => r.id === row.id);
  return rows.slice(at + 1).find((r) => r.reorder_group);
}

/**
 * The ids of a row and of those that go with it: the rows after it in its group with no
 * place of their own, as a step's own steps.
 */
export function blockOf(rowId: string, rows: RowOut[]): string[] {
  const [row, ...after] = rows.slice(rows.findIndex((r) => r.id === rowId));
  const next = after.findIndex((r) => r.reorder_group);
  return [row, ...(next < 0 ? after : after.slice(0, next))].map((r) => r.id);
}

/** Where a row shows in its group, to put it back there. */
export function placeOf(row: RowOut, { group, rows }: DrawnGroup): Place {
  return { group: group.key, beforeId: nextInOrder(rows, row)?.id };
}

/**
 * The move a row makes when dropped on a group's header, or `on` one of the group's
 * rows: on its upper half before it, on its lower half after it, and a step on a
 * project's row last in the project. Null where the target holds another kind. The group
 * is the one the target is drawn in, which the target may have left since.
 */
export function dropMove(
  row: RowOut,
  { group, name, rows }: DrawnGroup,
  on?: RowOut,
  upper = false,
): Move | null {
  const takes = (
    target: OrderGroupBody | null | undefined,
  ): target is OrderGroupBody =>
    !!target && target.kind === row.reorder_group?.kind;
  if (!on) {
    const target = group.reorder_group;
    return takes(target) ? moveInto(target, group.key, name) : null;
  }
  if (on.id === row.id) return null;
  if (on.reorder_group && takes(group.reorder_group)) {
    const others = rows.filter((r) => r.id !== row.id);
    return {
      request: {
        group: group.reorder_group,
        ...(upper ? { before_id: on.id } : { after_id: on.id }),
      },
      to: {
        group: group.key,
        beforeId: upper ? on.id : nextInOrder(others, on)?.id,
      },
      into: name,
    };
  }
  return takes(on.child_reorder_group)
    ? moveInto(on.child_reorder_group, on.id, rowTitle(on))
    : null;
}

/**
 * Where Move up and Move down take a row of `list`: past the next row of its group;
 * at the group's edge into the next group drawn, unless it is folded; and not out of
 * the one project whose steps the list shows.
 */
export function rowMoves(
  row: RowOut,
  { groups, project }: DrawnList,
): { up: Step; down: Step } {
  const title = rowTitle(row);
  const at = groups.findIndex((g) => g.rows.some((r) => r.id === row.id));
  const here = groups[at];
  const inOrder = here.rows.filter((r) => r.reorder_group);
  const place = inOrder.findIndex((r) => r.id === row.id);
  const step = (up: boolean): Step => {
    const by = up ? -1 : 1;
    const beside = inOrder[place + by];
    if (beside) {
      const other = rowTitle(beside);
      return {
        line: W[up ? "move.before" : "move.after"](other),
        said: W["say.moved"](title, up, other),
        move: dropMove(row, here, beside, up),
      };
    }
    const next = groups[at + by];
    if (project || !next?.group.reorder_group) {
      return {
        line: W["move.edge"](up, project),
        said: W["say.edge"](title, up, project),
        move: null,
      };
    }
    if (next.folded) {
      return {
        line: W["move.folded"](up),
        said: W["say.folded"](title, up, here.name),
        move: null,
      };
    }
    const first = up ? undefined : next.rows.find((r) => r.reorder_group);
    return {
      line: next.name,
      said: W["say.crossed"](title, up, next.name),
      move: dropMove(row, next, first, true),
    };
  };
  return { up: step(true), down: step(false) };
}
