import {
  type FocusEvent,
  type RefObject,
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { flushSync } from "react-dom";
import { reorderItem, undoChange } from "@/api/generated/home/home";
import type { ListResponse, RowOut } from "@/api/generated/model";
import { useBeginWrite } from "@/components/UndoToast";
import { useAnnounce } from "@/hooks/useAnnounce";
import { useKeyboardShortcut } from "@/hooks/useKeyboardShortcut";
import type { Place } from "@/hooks/useStableOrder";
import { type Undoable, useUndoableWrite } from "@/hooks/useUndoableWrite";
import { W } from "@/lib/home-words";
import { ROW_CONTROLS, rowTitle } from "./cells";
import {
  blockOf,
  type DrawnGroup,
  type DrawnList,
  type Move,
  placeOf,
  rowMoves,
  sameGroup,
} from "./reorder";

/** The key of a page's own list; a project's steps are keyed by its id. */
export const PAGE_LIST = "";

/** How long after the last key press a run of them is sent. */
const RUN_MS = 500;

/** A list on the page, with the way to put a row in it. */
interface OpenList extends DrawnList {
  place: (rowIds: string[], to: Place) => void;
  /** The server's order differs from the order shown. */
  stale: boolean;
}

/** A row on the page, the group it shows in, and the key of its list. */
interface FoundRow {
  row: RowOut;
  group: DrawnGroup;
  list: DrawnList;
  key: string;
}

/** A move being made, and where the row was. */
interface Moving {
  row: RowOut;
  move: Move;
  /** The ids of the row and of those that go with it. */
  block: string[];
  from: string;
  back: Place;
  /** Its group as shown will lose the row, and does not yet show it elsewhere. */
  leaves: boolean;
}

/** What moves a row; an undo moves it as a key does. */
type By = "drop" | "menu" | "key";

/** What a row's controls ask of the page's moves; it does not change. */
export interface RowMover {
  find: (rowId: string) => FoundRow | undefined;
  /**
   * Shows the row in its new place and sends the move. `by` a menu, its group unfolds;
   * by a key, the move waits for the next press.
   */
  make: (row: RowOut, move: Move, by: By) => void;
}

const subject = ({ row }: Moving) => rowTitle(row);
const key = ({ row }: Moving) => row.id;
const words = ({ row, move }: Moving) =>
  row.reorder_group && sameGroup(row.reorder_group, move.request.group)
    ? W["toast.moved"](rowTitle(row))
    : W["toast.moved_group"](rowTitle(row), move.into);

/** A row's controls, in order. */
const controlsOf = (row: Element | null | undefined) => [
  ...(row?.querySelectorAll<HTMLElement>(ROW_CONTROLS) ?? []),
];

const anyStale = (lists: Map<string, OpenList>) =>
  [...lists.values()].some((l) => l.stale);

export type Moves = ReturnType<typeof useMoves>;

/**
 * The moves of a page's rows, by a drag, Alt+Up and Alt+Down, or a menu: the row shows
 * in its new place at once, the moves are sent one at a time, each with one toast and
 * Undo, and a refused one takes the server's order. The page's lists, its own and each
 * expanded project's steps, `show` themselves here, so a step can go from one to
 * another. While the order shown differs by the page's own moves alone, it is not stale;
 * another person's change that lands meanwhile is held, as at any other time.
 */
export function useMoves(
  root: RefObject<HTMLElement | null>,
  read: ListResponse,
  /** Unfolds a group of the page's own list, by its key. */
  unfold?: (key: string) => void,
) {
  const announce = useAnnounce();
  const begin = useBeginWrite();
  const lists = useRef(new Map<string, OpenList>());
  const [stale, setStale] = useState(false);
  /** How many times the lists took the server's order. */
  const [taken, setTaken] = useState(0);
  /** The order shown differs from the server's by this page's moves alone. */
  const [own, setOwn] = useState(false);
  /** A move was refused or changed nothing, so the lists are to take the server's order. */
  const refused = useRef(false);
  /** The moves made and not yet settled. */
  const [waiting, setWaiting] = useState<Moving[]>([]);
  // The latest of what a move asks of the page, so the rows' mover never changes.
  const page = useRef({ read, unfold });
  useLayoutEffect(() => {
    page.current = { read, unfold };
  });

  /** The control of a moving row that keeps focus, and whether its row has come into view. */
  const held = useRef<{ rowId: string; control: number; seen: boolean }>(null);
  const elementOf = useCallback(
    (rowId: string) =>
      root.current?.querySelector(`[data-row-id="${CSS.escape(rowId)}"]`),
    [root],
  );
  /** Gives focus back to the held control where its row shows now, and brings the row into view. */
  const follow = useCallback(() => {
    const keep = held.current;
    const row = keep && elementOf(keep.rowId);
    const to = keep && controlsOf(row)[keep.control];
    if (!to) return;
    if (to !== document.activeElement) {
      to.focus({ preventScroll: true });
    } else if (keep.seen) return;
    keep.seen = true;
    row?.scrollIntoView({ block: "nearest" });
  }, [elementOf]);
  // Focus the person moves since is theirs.
  useEffect(() => {
    const release = () => {
      held.current = null;
    };
    window.addEventListener("keydown", release, true);
    window.addEventListener("pointerdown", release, true);
    return () => {
      window.removeEventListener("keydown", release, true);
      window.removeEventListener("pointerdown", release, true);
    };
  }, []);

  /** Records a list as drawn, or with null, gone. */
  const show = useCallback(
    (key: string, list: OpenList | null) => {
      if (list) lists.current.set(key, list);
      else lists.current.delete(key);
      setStale(anyStale(lists.current));
      follow();
    },
    [follow],
  );
  const find = useCallback((rowId: string): FoundRow | undefined => {
    for (const [key, list] of lists.current) {
      for (const group of list.groups) {
        const row = group.rows.find((r) => r.id === rowId);
        if (row) return { row, group, list, key };
      }
    }
  }, []);
  /** A group of the page's own list, by its key. */
  const groupNamed = useCallback(
    (key: string | undefined) =>
      lists.current.get(PAGE_LIST)?.groups.find((g) => g.group.key === key),
    [],
  );
  /**
   * Puts a row, with those that go with it, where a move or its undo takes it, in the
   * list `key` if that shows. Focus in the row stays on its control there; after a menu
   * it is on the menu's button. A dropped row is under the pointer; any other comes into
   * view.
   */
  const put = useCallback(
    (block: string[], to: Place, key: string, by: By) => {
      const [rowId] = block;
      const controls = controlsOf(elementOf(rowId));
      const control =
        by === "menu"
          ? controls.findIndex((c) => c.hasAttribute("aria-haspopup"))
          : controls.indexOf(document.activeElement as HTMLElement);
      held.current =
        control < 0 ? null : { rowId, control, seen: by === "drop" };
      if (!anyStale(lists.current)) setOwn(true);
      lists.current.get(key)?.place(block, to);
    },
    [elementOf],
  );

  const write = useCallback(
    async ({ row, move, block, back, from }: Moving): Promise<Undoable> => {
      /** Sends `send`; the lists take the server's order when it changes nothing. */
      const applied = async <T>(
        send: () => Promise<T>,
        changed: (answer: T) => boolean,
      ) => {
        let done = false;
        try {
          const answer = await send();
          done = changed(answer);
          return answer;
        } finally {
          if (!done) refused.current = true;
        }
      };
      const { change_id } = await applied(
        () => reorderItem(row.id, move.request),
        (answer) => !!answer.change_id,
      );
      if (!change_id) return {};
      return {
        undo: () => {
          put(block, back, from, "key");
          return applied(
            () => undoChange(change_id),
            (answer) => answer.undone,
          );
        },
      };
    },
    [put],
  );
  const { run, sending } = useUndoableWrite<Moving>({
    write,
    words,
    subject,
    key,
  });

  const onTheWay = [...waiting, ...sending];
  const moving = onTheWay.length > 0;
  // The moves are settled a timer later than sent: a refetch resolves before React Query
  // gives its rows to the page.
  useEffect(() => {
    if (moving) return;
    const settled = window.setTimeout(() => {
      flushSync(() => {
        setOwn(false);
        if (refused.current) setTaken((n) => n + 1);
      });
      refused.current = false;
      held.current = null;
    });
    return () => window.clearTimeout(settled);
  }, [moving]);
  useEffect(() => {
    if (stale) announce(W["say.order_changed"]);
  }, [stale, announce]);

  // The last move made and not sent: a run of key presses is one move.
  const pending = useRef<Moving | null>(null);
  const timer = useRef<number | undefined>(undefined);
  const queue = useRef<Promise<unknown>>(Promise.resolve());
  const send = useCallback(() => {
    window.clearTimeout(timer.current);
    const move = pending.current;
    if (!move) return;
    pending.current = null;
    queue.current = queue.current
      .then(() => run(move))
      .finally(() => setWaiting((all) => all.filter((m) => m !== move)));
  }, [run]);
  useEffect(() => send, [send]);

  const make = useCallback<RowMover["make"]>(
    (row, move, by) => {
      const found = find(row.id);
      if (!found) return;
      // The toast of the write before closes now, so its Undo is not taken for this move's.
      begin();
      if (pending.current?.row.id !== row.id) send();
      const was = pending.current;
      const { read, unfold } = page.current;
      // A step shown under its project goes to its new project's list, if that shows.
      const onPage = found.key === PAGE_LIST;
      const key = onPage ? PAGE_LIST : move.to.group;
      // A group this read does not have: the row keeps its spot until the next one.
      const unseen =
        onPage && !read.groups.some((g) => g.key === move.to.group);
      const next: Moving = {
        row,
        move,
        block: blockOf(row.id, found.group.rows),
        from: was?.from ?? found.key,
        back: was?.back ?? placeOf(row, found.group),
        leaves: unseen || key !== found.key,
      };
      pending.current = next;
      // A group new to the read comes last of those held, so the server's order is taken.
      if (unseen) refused.current = true;
      setWaiting((all) => [...all.filter((m) => m !== was), next]);
      if (by === "menu") unfold?.(move.to.group);
      const to = unseen ? { ...move.to, beforeId: row.id } : move.to;
      put(next.block, to, key, by);
      if (by === "key") {
        window.clearTimeout(timer.current);
        timer.current = window.setTimeout(send, RUN_MS);
      } else send();
    },
    [begin, find, put, send],
  );

  const press = (up: boolean) => {
    const row = document.activeElement?.closest<HTMLElement>("[data-row-id]");
    const found = root.current?.contains(row ?? null)
      ? find(row?.dataset.rowId ?? "")
      : undefined;
    if (!found) return;
    if (read.sorted_words) return announce(read.sorted_words);
    if (!found.row.can_drag) {
      return announce(W["say.cannot"](rowTitle(found.row)));
    }
    const { said, move } = rowMoves(found.row, found.list)[up ? "up" : "down"];
    announce(said);
    if (move) make(found.row, move, "key");
  };
  const enabled = read.reorders;
  useKeyboardShortcut(["alt", "ArrowUp"], () => press(true), { enabled });
  useKeyboardShortcut(["alt", "ArrowDown"], () => press(false), { enabled });

  return {
    groupNamed,
    mover: useMemo<RowMover>(() => ({ find, make }), [find, make]),
    show,
    /** Part of a list's reset key: the lists take the server's order as it changes. */
    taken,
    own,
    stale,
    sortAgain: () => {
      setTaken((n) => n + 1);
      announce(W["say.sorted_again"]);
    },
    /** The ids of the rows on their way to another list. */
    leaving: onTheWay.filter((m) => m.leaves).map((m) => m.row.id),
    /** Sends a run of presses once focus leaves its row. */
    onBlur: (e: FocusEvent) => {
      const to = e.relatedTarget?.closest<HTMLElement>("[data-row-id]");
      if (to?.dataset.rowId !== pending.current?.row.id) send();
    },
  };
}
