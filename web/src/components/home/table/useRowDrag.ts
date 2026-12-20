import {
  dropTargetForElements,
  monitorForElements,
} from "@atlaskit/pragmatic-drag-and-drop/adapter/element-adapter";
import { combine } from "@atlaskit/pragmatic-drag-and-drop/utils/combine";
import { autoScrollForElements } from "@atlaskit/pragmatic-drag-and-drop-auto-scroll/element";
import { type RefObject, useEffect, useState } from "react";
import { flushSync } from "react-dom";
import type { RowOut } from "@/api/generated/model";
import { useAnnounce } from "@/hooks/useAnnounce";
import { W } from "@/lib/home-words";
import { rowTitle } from "./cells";
import { dropMove, type Move } from "./reorder";
import { type Moves, PAGE_LIST } from "./useMoves";

/** Where the drop line starts in the lead: at a row's mark, or at a step's, one slot in. */
const MARK = 6;
const STEP_MARK = 30;

/** The line a dropped row would land on, in the pane's scrolled content. */
export interface DropLine {
  top: number;
  left: number;
  width: number;
}

/** What a drop here does: its move, with the line or the header or project's row that takes it. */
interface Hit {
  move: Move;
  line?: DropLine;
  taking?: string;
}

const hitIn = (data: Record<string | symbol, unknown> | undefined) =>
  (data?.hit as Hit | undefined) ?? null;

/** The last table row that goes with `row`: those after it that `goesWith` it. */
function blockEnd(
  row: HTMLElement,
  goesWith: (next: HTMLElement) => boolean,
): HTMLElement {
  let end = row;
  for (
    let next = row.nextElementSibling;
    next instanceof HTMLElement && goesWith(next);
    next = next.nextElementSibling
  ) {
    end = next;
  }
  return end;
}

/** The height of the empty groups' headers above `row`, which show only during a drag. */
const emptiesAbove = (pane: HTMLElement, row: Element | null) =>
  [...pane.querySelectorAll<HTMLElement>("tr[data-empty]")]
    .filter(
      (tr) =>
        row &&
        tr.compareDocumentPosition(row) & Node.DOCUMENT_POSITION_FOLLOWING,
    )
    .reduce((sum, tr) => sum + tr.getBoundingClientRect().height, 0);

/**
 * Drags of a table's rows by their grips. `dragged` is the row being dragged; `line`
 * shows where it would land, and `taking` is the header or project's row that would take
 * it last. A place that does not take the row is no target, so a drop there cancels.
 */
export function useRowDrag(
  pane: RefObject<HTMLElement | null>,
  table: HTMLElement | null,
  { groupNamed, mover }: Moves,
  enabled: boolean,
): { dragged: RowOut | null; line?: DropLine; taking?: string } {
  const announce = useAnnounce();
  const [dragged, setDragged] = useState<RowOut | null>(null);
  const [over, setOver] = useState<Omit<Hit, "move"> | null>(null);

  useEffect(() => {
    const scroller = pane.current;
    if (!enabled || !table || !scroller) return;
    const { find, make } = mover;

    /** The table row at a point. */
    const rowAt = (x: number, y: number) =>
      document.elementFromPoint(x, y)?.closest<HTMLElement>("tr") ?? null;
    const hitAt = (rowId: string, x: number, y: number): Hit | null => {
      const from = find(rowId);
      const tr = rowAt(x, y);
      if (!from || !tr) return null;
      const on = find(tr.dataset.rowId ?? "");
      const group = on?.group ?? groupNamed(tr.dataset.groupKey);
      if (!group) return null;
      const box = tr.getBoundingClientRect();
      const upper = y < box.top + box.height / 2;
      const move = dropMove(from.row, group, on?.row, upper);
      if (!move) return null;
      if (!move.request.before_id && !move.request.after_id) {
        return { move, taking: on?.row.id ?? group.group.key };
      }
      // A project's steps go with it, and so do rows with no place of their own.
      const end = blockEnd(tr, ({ dataset: { under, rowId } }) =>
        under === tr.dataset.rowId
          ? true
          : !!rowId && !find(rowId)?.row.reorder_group,
      );
      const edge = upper ? box.top : end.getBoundingClientRect().bottom;
      const at = scroller.getBoundingClientRect();
      const mark = from.key === PAGE_LIST ? MARK : STEP_MARK;
      return {
        move,
        line: {
          top: edge - at.top + scroller.scrollTop,
          left: box.left - at.left + scroller.scrollLeft + mark,
          width: box.width - mark,
        },
      };
    };
    const show = (hit: Hit | null) =>
      setOver((was) =>
        was?.taking === hit?.taking && was?.line?.top === hit?.line?.top
          ? was
          : hit,
      );
    /** Shows `row` as dragged, or none; the rows hold still as the empty groups come and go. */
    const setDrag = (row: RowOut | null, near: Element | null) => {
      // The browser clamps the scroll as the pane shrinks, so it is read first.
      const top = scroller.scrollTop - emptiesAbove(scroller, near);
      flushSync(() => {
        setDragged(row);
        setOver(null);
      });
      scroller.scrollTop = top + emptiesAbove(scroller, near);
    };

    return combine(
      dropTargetForElements({
        element: table,
        canDrop: ({ source, input }) =>
          !!hitAt(String(source.data.rowId), input.clientX, input.clientY),
        getData: ({ source, input }) => ({
          hit: hitAt(String(source.data.rowId), input.clientX, input.clientY),
        }),
      }),
      monitorForElements({
        onDragStart: ({ source }) => {
          const row = find(String(source.data.rowId))?.row;
          if (!row) return;
          setDrag(row, source.element);
          announce(W["say.drag_start"](rowTitle(row)));
        },
        onDrag: ({ location }) =>
          show(hitIn(location.current.dropTargets[0]?.data)),
        onDropTargetChange: ({ location }) =>
          show(hitIn(location.current.dropTargets[0]?.data)),
        onDrop: ({ source, location }) => {
          const row = find(String(source.data.rowId))?.row;
          const { dropTargets, input } = location.current;
          const hit = hitIn(dropTargets[0]?.data);
          setDrag(
            null,
            hit ? rowAt(input.clientX, input.clientY) : source.element,
          );
          if (!row) return;
          if (hit) make(row, hit.move, "drop");
          else announce(W["say.drag_cancel"](rowTitle(row)));
        },
      }),
      autoScrollForElements({ element: scroller }),
    );
  }, [announce, enabled, groupNamed, mover, pane, table]);

  return { dragged, line: over?.line, taking: over?.taking };
}
