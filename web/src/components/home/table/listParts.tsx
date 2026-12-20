import { ArrowDownUp, Plus } from "lucide-react";
import {
  type ReactNode,
  type RefObject,
  useEffect,
  useLayoutEffect,
  useRef,
} from "react";
import { errorText } from "@/api/client";
import type { GroupOut, ListResponse, RowOut } from "@/api/generated/model";
import { Banner } from "@/components/Banner";
import { Button } from "@/components/Button";
import { InlineError } from "@/components/InlineError";
import { InlineLoading, PageEmpty } from "@/components/PageStates";
import { useAnnounce } from "@/hooks/useAnnounce";
import {
  useEditSearchParams,
  useSearchParam,
  useSearchParamList,
} from "@/hooks/useSearchParam";
import { useStableOrder } from "@/hooks/useStableOrder";
import { cn } from "@/lib/cn";
import { W } from "@/lib/home-words";
import { rowTitle } from "./cells";
import type { DrawnList } from "./reorder";
import { type Moves, PAGE_LIST } from "./useMoves";

/**
 * The pieces a Home list read shares between the table and the phone's list: its
 * groups as shown, what it says as it changes, and its empty, failed, sorted and
 * next-page states.
 */

/** Where a pane's controls outside the list take focus: Group, else search. */
const FOCUS_AFTER_ORDER = ["group", "search"];

/** The list's subject: a change of it shows the list from its top, in the server's order. */
export function listKey(read: ListResponse): string {
  const filters = read.controls.filters.flatMap((f) =>
    f.active.map((v) => `${f.key}:${v}`),
  );
  return [
    read.kind,
    read.view,
    read.q ?? "",
    read.sort,
    read.group,
    ...filters,
  ].join("\n");
}

/** A group as shown: its place in the read, its rows, and whether its Add row shows. */
interface ShownGroup {
  group: GroupOut;
  /** Its index in the read's groups. */
  at: number;
  rows: RowOut[];
  /** It adds, and every row of it has loaded. */
  adds: boolean;
}

/** A first-level group, with its second-level groups shown, or null with none. */
export interface TopGroup extends ShownGroup {
  kids: ShownGroup[] | null;
}

/**
 * The first-level groups to show, in the order shown (`groups`), each with its rows in
 * the order shown and the group a shown row keeps (`groupOf`). A group's place in the
 * read decides when it shows: once a row of it has loaded, or in turn when it is empty;
 * its Add row once all its rows have loaded. An empty second-level group shows only
 * beside the group of the row `dragged`, to drop it in.
 */
function shownGroups(
  read: ListResponse,
  groups: GroupOut[],
  rows: RowOut[],
  groupOf: (id: string) => string,
  dragged: string | undefined,
): TopGroup[] {
  const index = new Map(read.groups.map((g, i) => [g.key, i]));
  const byGroup = new Map<string, RowOut[]>();
  for (const row of rows) {
    const held = groupOf(row.id);
    const key = index.has(held) ? held : row.group_key;
    const list = byGroup.get(key);
    if (list) list.push(row);
    else byGroup.set(key, [row]);
  }
  const loaded = read.rows.reduce(
    (last, row) => Math.max(last, index.get(row.group_key) ?? -1),
    -1,
  );
  const allLoaded = read.next_cursor === null;
  const adds = (group: GroupOut, last: number) =>
    !!group.add_label && (allLoaded || last < loaded);

  return groups
    .filter((g) => !g.parent_key)
    .flatMap((group) => {
      const at = index.get(group.key) ?? 0;
      const kids = groups.filter((g) => g.parent_key === group.key);
      const last = kids.reduce(
        (m, k) => Math.max(m, index.get(k.key) ?? m),
        at,
      );
      const shown =
        byGroup.has(group.key) ||
        kids.some((k) => byGroup.has(k.key)) ||
        (group.count === 0 && (allLoaded || at <= loaded));
      if (!shown) return [];
      const empties = kids.some((k) =>
        byGroup.get(k.key)?.some((r) => r.id === dragged),
      );
      return [
        {
          group,
          at,
          rows: byGroup.get(group.key) ?? [],
          adds: adds(group, last),
          kids:
            kids.length === 0
              ? null
              : kids
                  .filter((k) => empties || byGroup.has(k.key))
                  .map((kid) => {
                    const kidAt = index.get(kid.key) ?? last;
                    return {
                      group: kid,
                      at: kidAt,
                      rows: byGroup.get(kid.key) ?? [],
                      adds: adds(kid, kidAt),
                    };
                  }),
        },
      ];
    });
}

/** A list's `busy` when its page sends no actions. */
export const NEVER_BUSY = () => false;

const rowId = (row: RowOut) => row.id;
const rowGroup = (row: RowOut) => row.group_key;
const groupKey = (group: GroupOut) => group.key;

/**
 * A list read in the order shown: a write can move a row or a group, and each keeps its
 * place while the page is open; a row the person moves goes where they put it. The list
 * shows itself to the page's `moves`, which apply the server's order ("Sort again"). A
 * change of the list's subject (`listKey`) applies it too. `project` is the row whose
 * steps the list is, and `dragged` the id of the row being dragged.
 */
export function useListOrder(
  read: ListResponse,
  moves: Moves,
  {
    isFolded,
    project,
    dragged,
  }: {
    isFolded: (group: GroupOut) => boolean;
    project?: RowOut;
    dragged?: string;
  },
): { rows: RowOut[]; groups: TopGroup[]; drawn: DrawnList } {
  const { show } = moves;
  const resetKey = `${moves.taken}\n${listKey(read)}`;
  const rows = useStableOrder(read.rows, {
    id: rowId,
    resetKey,
    group: rowGroup,
  });
  const held = useStableOrder(read.groups, { id: groupKey, resetKey });
  const groups = shownGroups(read, held.rows, rows.rows, rows.groupOf, dragged);
  const title = project && rowTitle(project);
  const drawn: DrawnList = {
    project: title,
    groups: groups.flatMap((top) =>
      (top.kids ?? [top]).map(({ group, rows }) => ({
        group,
        rows,
        folded: isFolded(top.group),
        name:
          title ??
          (top.kids
            ? W["move.into_group"](top.group.label, group.label)
            : group.label),
      })),
    ),
  };

  const key = project?.id ?? PAGE_LIST;
  const stale = (rows.stale || held.stale) && !moves.own;
  useLayoutEffect(() => show(key, { ...drawn, place: rows.place, stale }));
  useLayoutEffect(() => () => show(key, null), [show, key]);

  const announce = useAnnounce();
  const searched = useRef(read.q);
  useEffect(() => {
    if (searched.current === read.q) return;
    searched.current = read.q;
    if (read.total !== null) announce(W["say.rows"](read.total));
  }, [read.q, read.total, announce]);
  return { rows: rows.rows, groups, drawn };
}

/**
 * Loads the next page once each time `foot` comes within 400 px of `root`'s view (the
 * viewport without one), while `enabled`.
 */
export function useLoadOnReach(
  foot: RefObject<Element | null>,
  root: RefObject<Element | null> | null,
  enabled: boolean,
  load: (() => void) | undefined,
) {
  const armed = useRef(true);
  const latest = useRef(load);
  useEffect(() => {
    latest.current = load;
  });
  useEffect(() => {
    const el = foot.current;
    if (!enabled || !el || typeof IntersectionObserver === "undefined") return;
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting) armed.current = true;
        else if (armed.current) {
          armed.current = false;
          latest.current?.();
        }
      },
      { root: root?.current ?? null, rootMargin: "0px 0px 400px 0px" },
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, [enabled, foot, root]);
}

/** In place of rows not there yet: a spinner, or the failure in the server's words with Try again. */
export function NoRowsYet({
  error,
  onRetry,
}: {
  error?: unknown;
  onRetry?: () => void;
}) {
  if (!error) return <InlineLoading quiet label={W["state.loading_name"]} />;
  return (
    <InlineError onRetry={onRetry}>
      {errorText(error, W["state.error"])}
    </InlineError>
  );
}

/** The next page's foot: its spinner, its failure with Try again, else Load more. */
export function LoadMore({
  loading,
  error,
  onRetry,
  onPress,
}: {
  loading: boolean;
  error: unknown;
  onRetry?: () => void;
  onPress: () => void;
}) {
  if (loading) return <NoRowsYet />;
  if (error) return <NoRowsYet error={error} onRetry={onRetry} />;
  return (
    <Button variant="quiet" onClick={onPress}>
      {W["table.load_more"]}
    </Button>
  );
}

/** A refetch failed: the server's words, else "Could not refresh", and Try again. */
export function RefreshBanner({
  error,
  onRetry,
  className,
}: {
  error: unknown;
  onRetry?: () => void;
  className?: string;
}) {
  return (
    <Banner
      tone="destructive"
      role="status"
      className={className}
      title={
        <span className="flex flex-1 flex-wrap items-center gap-x-3">
          {errorText(error, W["state.refresh_error"])}
          <button
            type="button"
            onClick={onRetry}
            className="font-medium underline underline-offset-2"
          >
            {W["state.retry"]}
          </button>
        </span>
      }
    />
  );
}

/**
 * "{sorted_words} · Back to order": Back to order drops the sort and the grouping, and
 * focus goes to Group, else search.
 */
export function SortedLine({
  words,
  className,
}: {
  words: string;
  className?: string;
}) {
  const announce = useAnnounce();
  const [, edit] = useEditSearchParams();
  const backToOrder = () => {
    edit(
      (params) => {
        params.delete("sort");
        params.delete("group");
      },
      { replace: true },
    );
    for (const control of FOCUS_AFTER_ORDER) {
      const el = document.querySelector<HTMLElement>(
        `[data-toolbar-control="${control}"]`,
      );
      const target = el?.matches("input, button")
        ? el
        : el?.querySelector<HTMLElement>("button");
      if (target) {
        target.focus({ preventScroll: true });
        break;
      }
    }
    announce(W["sorted.line"]);
  };
  return (
    <p
      className={cn(
        "flex h-8 items-center gap-2 rounded-lg border border-warning-border bg-warning-muted px-3 text-sm text-warning-muted-foreground",
        className,
      )}
    >
      <ArrowDownUp aria-hidden className="size-4 shrink-0" />
      <span className="truncate">
        {words} ·{" "}
        <button
          type="button"
          onClick={backToOrder}
          className="font-medium underline underline-offset-2"
        >
          {W["sorted.line"]}
        </button>
      </span>
    </p>
  );
}

/**
 * An empty list: the read's words and the page's icon, with Clear search, else Clear
 * filters, else the page's Add where it adds.
 */
export function ListEmpty({
  read,
  icon,
  addType,
  onAdd,
  size,
}: {
  read: ListResponse;
  icon: ReactNode;
  addType?: string;
  onAdd?: (group: GroupOut | null) => void;
  size?: "default" | "compact";
}) {
  const [, setQ] = useSearchParam("q");
  const [, setFilters] = useSearchParamList("filter");
  const filtered = read.controls.filters.some((f) => f.active.length > 0);
  return (
    <PageEmpty
      size={size}
      icon={icon}
      heading={read.empty.title}
      action={
        read.q ? (
          <Button variant="quiet" onClick={() => setQ(null)}>
            {W["state.clear_search"]}
          </Button>
        ) : filtered ? (
          <Button variant="quiet" onClick={() => setFilters([])}>
            {W["filter.clear"]}
          </Button>
        ) : addType && onAdd ? (
          <Button
            size="compact"
            icon={<Plus aria-hidden className="size-4" />}
            aria-label={W["shell.add_name"](addType)}
            onClick={() => onAdd(null)}
          >
            {W["shell.add"]}
          </Button>
        ) : undefined
      }
    />
  );
}
