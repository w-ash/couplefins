import { ArrowDownUp, Plus } from "lucide-react";
import {
  Fragment,
  type ReactNode,
  type RefObject,
  useEffect,
  useId,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { errorText } from "@/api/client";
import type {
  ActionOut,
  ColumnOut,
  GroupOut,
  LinkOut,
  ListResponse,
  RowOut,
} from "@/api/generated/model";
import { Banner } from "@/components/Banner";
import { Button } from "@/components/Button";
import { InlineError } from "@/components/InlineError";
import {
  InlineLoading,
  PageEmpty,
  PageError,
  PageLoading,
} from "@/components/PageStates";
import { useAnnounce } from "@/hooks/useAnnounce";
import { useScrollRestore } from "@/hooks/useScrollRestore";
import {
  useEditSearchParams,
  useSearchParam,
  useSearchParamList,
} from "@/hooks/useSearchParam";
import { SORT_AGAIN, useStableOrder } from "@/hooks/useStableOrder";
import { cn } from "@/lib/cn";
import { W } from "@/lib/home-words";
import { type CellActions, CellActionsProvider } from "./cells";
import { GroupHeader, SubGroupHeader } from "./GroupHeader";
import { HeaderRow } from "./HeaderRow";
import { AddRow, TableRow } from "./TableRow";
import {
  type ColumnLayout,
  isLead,
  isTitle,
  layoutColumns,
  publishLayout,
  useTableLayout,
} from "./useTableLayout";

export interface HomeTableProps {
  /** The list read, merged across its loaded pages; undefined until the first load. */
  read: ListResponse | undefined;
  /** The table's kind, which keys its stored columns and folds. */
  kind: string;
  /** The first load failed (no read yet), or a refetch failed (the read stays). */
  error?: unknown;
  onRetry?: () => void;
  /** A change of view, search, filter, sort or group is loading; the last rows stay. */
  changing?: boolean;
  /** The id of the row open in the panel. */
  openId?: string | null;
  /** The address of a row's record, for its title link. */
  hrefOf: (link: LinkOut) => string;
  onOpen: (link: LinkOut) => void;
  /** Runs an action the read sends: a row's toggle, or an action cell's button. */
  onAction: (row: RowOut, action: ActionOut) => void;
  /** Whether a row's action is being sent; its control shows it pending. */
  busy?: (row: RowOut, action: ActionOut) => boolean;
  /** Opens the page's way to add a record, to a group or (null) from the empty state. */
  onAdd?: (group: GroupOut | null) => void;
  /** What the empty state's Add makes, when the page makes one: "task". */
  addType?: string;
  /** The page's nav icon, for the empty state. */
  emptyIcon: ReactNode;
  /** The id of the page's heading, which names the table. */
  labelledBy?: string;
  onLoadMore?: () => void;
  loadingMore?: boolean;
  loadMoreError?: unknown;
  /** What the pane holds above the table and below it, scrolling with it: a record's page. */
  before?: ReactNode;
  after?: ReactNode;
  /** What a group shows at its foot in place of an Add row: a link to more of it. */
  groupFoot?: (group: GroupOut) => ReactNode;
  /** A group to unfold and bring into view once, as a link to it asks. */
  reveal?: string | null;
}

const rowId = (row: RowOut) => row.id;
const NEVER_BUSY = () => false;
const rowGroup = (row: RowOut) => row.group_key;
const groupKey = (group: GroupOut) => group.key;

/** The column header's height, which the level-one group headers stick under. */
const HEADER_PX = 32;
/** The "Sort again" pill sits this far under the column header, and never above the pane's top 40. */
const PILL_GAP = 8;
const PILL_TOP = 40;

/** Where a pane's controls outside the table take focus: Group, else search. */
const FOCUS_AFTER_ORDER = ["group", "search"];

/** The table pane: a box for the "Sort again" pill, and the scroller inside it. */
function Pane({
  scroller,
  pill,
  children,
}: {
  scroller?: RefObject<HTMLDivElement | null>;
  pill?: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="relative min-w-0 flex-1">
      {pill}
      <div
        ref={scroller}
        data-home-pane
        className="h-full overflow-auto px-6 pb-20 [scrollbar-gutter:stable]"
      >
        {children}
      </div>
    </div>
  );
}

/** The width of a box's content, kept current as it resizes; null until measured. */
function useContentWidth(ref: RefObject<HTMLElement | null>): number | null {
  const [width, setWidth] = useState<number | null>(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const style = getComputedStyle(el);
    setWidth(
      el.clientWidth -
        (Number.parseFloat(style.paddingLeft) || 0) -
        (Number.parseFloat(style.paddingRight) || 0),
    );
    const observer = new ResizeObserver(([entry]) =>
      setWidth(Math.floor(entry.contentRect.width)),
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, [ref]);
  return width;
}

/**
 * A Home list read as a table: the column header, groups that fold, groups and rows in
 * the order first shown, the Add rows, and the next page. It fits its columns to the
 * pane, and shows the read's empty, loading and failed states in place of rows.
 */
export function HomeTable(props: HomeTableProps) {
  if (props.read) return <LoadedTable {...props} read={props.read} />;
  return (
    <Pane>
      {props.before}
      {props.error ? (
        <div className="mt-2">
          <PageError
            error={props.error}
            onRetry={() => props.onRetry?.()}
            fallback={W["state.error"]}
          />
        </div>
      ) : (
        <PageLoading quiet label={W["state.loading_name"]} />
      )}
    </Pane>
  );
}

function LoadedTable({
  read,
  kind,
  error,
  onRetry,
  changing = false,
  openId,
  hrefOf,
  onOpen,
  onAction,
  busy = NEVER_BUSY,
  onAdd,
  addType,
  emptyIcon,
  labelledBy,
  onLoadMore,
  loadingMore = false,
  loadMoreError,
  before,
  after,
  groupFoot,
  reveal,
}: HomeTableProps & { read: ListResponse }) {
  const announce = useAnnounce();
  const layout = useTableLayout(kind);
  const scrollerRef = useRef<HTMLDivElement>(null);
  const avail = useContentWidth(scrollerRef);
  useScrollRestore(scrollerRef, "pane", avail !== null);
  const bodyId = useId();

  // Handlers through a ref, so rows stay memoized while the page renders new ones.
  const handlers = useRef({
    hrefOf,
    onOpen,
    onAction,
    onLoadMore,
  });
  useLayoutEffect(() => {
    handlers.current = { hrefOf, onOpen, onAction, onLoadMore };
  });
  const actions = useMemo<CellActions>(
    () => ({
      hrefOf: (link) => handlers.current.hrefOf(link),
      onOpen: (link) => handlers.current.onOpen(link),
      onAction: (row, action) => handlers.current.onAction(row, action),
      busy,
    }),
    [busy],
  );

  const activeFilters = read.controls.filters.flatMap((f) =>
    f.active.map((v) => `${f.key}:${v}`),
  );
  const resetKey = [
    read.kind,
    read.view,
    read.q ?? "",
    read.sort,
    read.group,
    ...activeFilters,
  ].join("\n");
  const order = useStableOrder(read.rows, {
    id: rowId,
    resetKey,
    group: rowGroup,
  });
  // A write can move a group, as it moves a row: a group keeps its place too.
  const groupOrder = useStableOrder(read.groups, { id: groupKey, resetKey });
  const stale = order.stale || groupOrder.stale;

  // The columns shown at this width and their widths, a drag's width among them; a
  // column dropped before returns only with room to spare.
  const [draft, setDraft] = useState<{ key: string; width: number } | null>(
    null,
  );
  const choices = draft
    ? {
        ...layout.choices,
        widths: { ...layout.choices.widths, [draft.key]: draft.width },
      }
    : layout.choices;
  const fitKey = `${avail}|${JSON.stringify(choices)}|${read.columns
    .map((c) => `${c.key}:${c.width}:${c.hidden}:${c.grouped}`)
    .join(",")}`;
  const [fit, setFit] = useState<{ key: string; shown: ColumnLayout | null }>({
    key: "",
    shown: null,
  });
  let shownLayout = fit.shown;
  if (avail !== null && fit.key !== fitKey) {
    shownLayout = layoutColumns(read.columns, {
      avail,
      choices,
      dropped: fit.shown?.dropped ?? [],
    });
    setFit({ key: fitKey, shown: shownLayout });
  }
  useEffect(() => {
    if (shownLayout) publishLayout(kind, shownLayout);
  }, [kind, shownLayout]);
  const visible = shownLayout?.shown ?? [];
  const widths = shownLayout?.widths ?? {};
  const widthShown = (c: ColumnOut) => widths[c.key] ?? 0;
  // A column that can drop takes no more than the title can give, so widening it
  // never drops it.
  const title = visible.find(isTitle);
  const widest = (c: ColumnOut, width: number) =>
    c.drop_rank === null || !title
      ? width
      : Math.min(width, widthShown(c) + widthShown(title) - title.min_width);

  // A change of what the table shows starts at the top, and a search says how many rows it has.
  const shownKey = useRef(resetKey);
  useLayoutEffect(() => {
    if (shownKey.current === resetKey) return;
    shownKey.current = resetKey;
    scrollerRef.current?.scrollTo({ top: 0 });
  }, [resetKey]);
  const searched = useRef(read.q);
  useEffect(() => {
    if (searched.current === read.q) return;
    searched.current = read.q;
    if (read.total !== null) announce(W["say.rows"](read.total));
  }, [read.q, read.total, announce]);

  // A group a link asks for: unfolded, and brought up under the column header, once.
  const revealed = useRef(false);
  useLayoutEffect(() => {
    const scroller = scrollerRef.current;
    const at = read.groups.findIndex((g) => g.key === reveal);
    if (revealed.current || at < 0 || !scroller) return;
    revealed.current = true;
    const group = read.groups[at];
    if (layout.isFolded(read.group, group)) {
      layout.setFolded(read.group, [group], false);
    }
    requestAnimationFrame(() => {
      const body = scroller.querySelector(`[id="${bodyId}-${at}"]`);
      if (!body) return;
      scroller.scrollTop +=
        body.getBoundingClientRect().top -
        scroller.getBoundingClientRect().top -
        HEADER_PX;
    });
  });

  // "Sort again": announced once as it shows, kept under the column header as the
  // pane scrolls; from the pill, focus goes to the first title in view.
  const wasStale = useRef(false);
  useEffect(() => {
    if (stale && !wasStale.current) announce(W["say.order_changed"]);
    wasStale.current = stale;
  }, [stale, announce]);
  const pillRef = useRef<HTMLButtonElement>(null);
  useLayoutEffect(() => {
    const pill = pillRef.current;
    const scroller = scrollerRef.current;
    if (!pill || !scroller) return;
    const place = () => {
      const head = scroller.querySelector("thead");
      const under = head
        ? head.getBoundingClientRect().bottom -
          scroller.getBoundingClientRect().top +
          PILL_GAP
        : PILL_TOP;
      pill.style.top = `${Math.max(PILL_TOP, under)}px`;
    };
    place();
    let frame = 0;
    const onScroll = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(place);
    };
    scroller.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      scroller.removeEventListener("scroll", onScroll);
      cancelAnimationFrame(frame);
    };
  });
  const refocus = useRef(false);
  useLayoutEffect(() => {
    if (!refocus.current || stale) return;
    refocus.current = false;
    const scroller = scrollerRef.current;
    if (!scroller) return;
    const top = scroller.getBoundingClientRect().top + HEADER_PX;
    const titles = scroller.querySelectorAll<HTMLElement>("th[scope=row] a");
    [...titles]
      .find((t) => t.getBoundingClientRect().bottom > top)
      ?.focus({ preventScroll: true });
  });
  const sortAgain = () => {
    refocus.current = document.activeElement === pillRef.current;
    order.sortAgain();
    groupOrder.sortAgain();
    announce(W["say.sorted_again"]);
  };

  // The next page loads once each time the foot scrolls near; while the foot stays in
  // view after a page lands, Load more is the way on.
  const footRef = useRef<HTMLTableRowElement>(null);
  const armed = useRef(true);
  // The foot is drawn once the pane is measured.
  const canLoad =
    avail !== null && !!read.next_cursor && !loadingMore && !loadMoreError;
  useEffect(() => {
    const foot = footRef.current;
    if (!canLoad || !foot || typeof IntersectionObserver === "undefined")
      return;
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting) armed.current = true;
        else if (armed.current) {
          armed.current = false;
          handlers.current.onLoadMore?.();
        }
      },
      { root: scrollerRef.current, rootMargin: "0px 0px 400px 0px" },
    );
    observer.observe(foot);
    return () => observer.disconnect();
  }, [canLoad]);
  const shownBefore = useRef<Set<string> | null>(null);
  useLayoutEffect(() => {
    const was = shownBefore.current;
    const scroller = scrollerRef.current;
    // Each load ends the wait, whether it brought rows or failed.
    if (!was || loadingMore || !scroller) return;
    shownBefore.current = null;
    const fresh = order.rows.filter((r) => !was.has(r.id));
    if (fresh.length === 0) return;
    for (const row of fresh) {
      const link = scroller.querySelector<HTMLElement>(
        `[data-row-id="${CSS.escape(row.id)}"] th a`,
      );
      if (link) {
        link.focus({ preventScroll: true });
        break;
      }
    }
    announce(W["say.loaded"]);
  });

  const viewDefaults = read.controls.views.find((v) => v.key === read.view);
  const [, setSort] = useSearchParam("sort", viewDefaults?.sort ?? "");
  const [, setQ] = useSearchParam("q");
  const [, setFilters] = useSearchParamList("filter");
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

  const sortOut = read.controls.sorts.find((s) => s.key === read.sort);
  const density = layout.density;
  const colSpan = visible.length;
  const lead = visible.some(isLead);

  const pill = stale && (
    <button
      ref={pillRef}
      type="button"
      onClick={sortAgain}
      className="absolute left-1/2 z-[25] flex h-8 -translate-x-1/2 items-center gap-2 rounded-full border border-border bg-card px-3 text-sm font-medium text-foreground shadow-sm hover:bg-muted"
    >
      <ArrowDownUp aria-hidden className="size-4" />
      {SORT_AGAIN}
    </button>
  );

  return (
    <CellActionsProvider value={actions}>
      <Pane scroller={scrollerRef} pill={pill}>
        {before}
        {!!error && (
          <Banner
            tone="destructive"
            role="status"
            className="mb-2"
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
        )}
        {read.sorted_words && (
          <p className="mb-2 flex h-8 items-center gap-2 rounded-lg border border-warning-border bg-warning-muted px-3 text-sm text-warning-muted-foreground">
            <ArrowDownUp aria-hidden className="size-4 shrink-0" />
            <span className="truncate">
              {read.sorted_words} ·{" "}
              <button
                type="button"
                onClick={backToOrder}
                className="font-medium underline underline-offset-2"
              >
                {W["sorted.line"]}
              </button>
            </span>
          </p>
        )}
        {avail !== null && (
          <table
            aria-labelledby={labelledBy}
            aria-busy={changing || undefined}
            style={{
              width: visible.reduce((sum, c) => sum + widthShown(c), 0),
            }}
            className={cn(
              "table-fixed border-separate border-spacing-0",
              "[&>tbody]:transition-opacity [&>tbody]:duration-150",
              changing && "[&>tbody]:opacity-60 [&>tbody]:delay-150",
            )}
          >
            <colgroup>
              {visible.map((c) => (
                <col key={c.key} style={{ width: widthShown(c) }} />
              ))}
            </colgroup>
            <thead>
              <HeaderRow
                columns={visible}
                widthOf={widthShown}
                sort={read.sort}
                direction={sortOut?.direction}
                onSort={(key) => setSort(key === read.sort ? null : key)}
                onDraft={(column, width) =>
                  setDraft(
                    width === null
                      ? null
                      : { key: column.key, width: widest(column, width) },
                  )
                }
                onCommit={(column, width) =>
                  layout.setWidth(
                    column,
                    width === null ? null : widest(column, width),
                  )
                }
              />
            </thead>
            {order.rows.length === 0 ? (
              <tbody>
                <tr>
                  <td colSpan={colSpan}>
                    <PageEmpty
                      size="compact"
                      icon={emptyIcon}
                      heading={read.empty.title}
                      action={
                        read.q ? (
                          <Button variant="quiet" onClick={() => setQ(null)}>
                            {W["state.clear_search"]}
                          </Button>
                        ) : activeFilters.length > 0 ? (
                          <Button
                            variant="quiet"
                            onClick={() => setFilters([])}
                          >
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
                  </td>
                </tr>
              </tbody>
            ) : (
              <Groups
                read={read}
                groups={groupOrder.rows}
                rows={order.rows}
                groupOf={order.groupOf}
                columns={visible}
                lead={lead}
                density={density}
                openId={openId ?? null}
                bodyId={bodyId}
                isFolded={(g) => layout.isFolded(read.group, g)}
                onFold={(g, folded) =>
                  layout.setFolded(read.group, [g], folded)
                }
                onAdd={onAdd}
                groupFoot={groupFoot}
              />
            )}
            {read.next_cursor && (
              <tfoot>
                <tr ref={footRef}>
                  <td colSpan={colSpan} className="h-10 bg-card px-2">
                    {loadingMore ? (
                      <InlineLoading quiet label={W["state.loading_name"]} />
                    ) : loadMoreError ? (
                      <InlineError onRetry={onLoadMore}>
                        {errorText(loadMoreError, W["state.error"])}
                      </InlineError>
                    ) : (
                      <Button
                        variant="quiet"
                        onClick={() => {
                          shownBefore.current = new Set(order.rows.map(rowId));
                          onLoadMore?.();
                        }}
                      >
                        {W["table.load_more"]}
                      </Button>
                    )}
                  </td>
                </tr>
              </tfoot>
            )}
          </table>
        )}
        {after}
      </Pane>
    </CellActionsProvider>
  );
}

/**
 * The groups, in the order shown, and their rows. A group shows once a row of it has
 * loaded, or in turn when it is empty; its Add row shows once all its rows have loaded.
 * A folded group shows its header alone.
 */
function Groups({
  read,
  groups,
  rows,
  groupOf,
  columns,
  lead,
  density,
  openId,
  bodyId,
  isFolded,
  onFold,
  onAdd,
  groupFoot,
}: {
  read: ListResponse;
  groups: GroupOut[];
  rows: RowOut[];
  groupOf: (id: string) => string;
  columns: ColumnOut[];
  lead: boolean;
  density: "compact" | "comfortable";
  openId: string | null;
  bodyId: string;
  isFolded: (group: GroupOut) => boolean;
  onFold: (group: GroupOut, folded: boolean) => void;
  onAdd?: (group: GroupOut) => void;
  groupFoot?: (group: GroupOut) => ReactNode;
}) {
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
  const colSpan = columns.length;
  // The title's text starts after the lead and its cell padding.
  const indent = (lead ? 36 : 0) + 8;

  // A body's id carries its group's place; a key need not be a valid id.
  const body = (key: string) => `${bodyId}-${index.get(key)}`;
  const rowsOf = (group: GroupOut) =>
    (byGroup.get(group.key) ?? []).map((row) => (
      <TableRow
        key={row.id}
        row={row}
        columns={columns}
        open={row.id === openId}
        density={density}
      />
    ));
  const foot = (group: GroupOut) => {
    const shown = groupFoot?.(group);
    return (
      shown && (
        <tr>
          {lead && <td className="h-8 border-b border-border-muted" />}
          <td
            colSpan={colSpan - (lead ? 1 : 0)}
            className="h-8 border-b border-border-muted px-2 text-sm"
          >
            {shown}
          </td>
        </tr>
      )
    );
  };
  const addRow = (group: GroupOut, last: number) =>
    group.add_allowed &&
    group.add_label &&
    onAdd &&
    (allLoaded || last < loaded) && (
      <AddRow group={group} columns={columns} density={density} onAdd={onAdd} />
    );

  return groups
    .filter((g) => !g.parent_key)
    .map((group) => {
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
      if (!shown) return null;
      const folded = isFolded(group);
      const kidsShown = kids.filter((k) => byGroup.has(k.key));
      const header = (
        <GroupHeader
          group={group}
          colSpan={colSpan}
          folded={folded}
          onToggle={() => onFold(group, !folded)}
          controls={
            kids.length > 0
              ? kidsShown.map((k) => body(k.key)).join(" ")
              : body(group.key)
          }
        />
      );
      if (kids.length === 0) {
        return (
          <tbody key={group.key} id={body(group.key)}>
            {header}
            {!folded && rowsOf(group)}
            {!folded && addRow(group, last)}
            {!folded && foot(group)}
          </tbody>
        );
      }
      const add = !folded && addRow(group, last);
      return (
        <Fragment key={group.key}>
          <tbody>{header}</tbody>
          {!folded &&
            kidsShown.map((kid) => (
              <tbody key={kid.key} id={body(kid.key)}>
                <SubGroupHeader group={kid} colSpan={colSpan} indent={indent} />
                {rowsOf(kid)}
                {addRow(kid, index.get(kid.key) ?? last)}
              </tbody>
            ))}
          {add && <tbody>{add}</tbody>}
        </Fragment>
      );
    });
}
