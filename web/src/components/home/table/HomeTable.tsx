import { ArrowDownUp } from "lucide-react";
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
import type {
  ActionOut,
  ColumnOut,
  GroupOut,
  LinkOut,
  ListResponse,
  RowOut,
} from "@/api/generated/model";
import { PageError, PageLoading } from "@/components/PageStates";
import { useAnnounce } from "@/hooks/useAnnounce";
import { useScrollRestore } from "@/hooks/useScrollRestore";
import { useSearchParam } from "@/hooks/useSearchParam";
import { cn } from "@/lib/cn";
import { W } from "@/lib/home-words";
import { type CellActions, CellActionsProvider } from "./cells";
import { GroupHeader, SubGroupHeader } from "./GroupHeader";
import { HeaderRow } from "./HeaderRow";
import {
  ListEmpty,
  LoadMore,
  listKey,
  NEVER_BUSY,
  RefreshBanner,
  SortedLine,
  type TopGroup,
  useListOrder,
  useLoadOnReach,
} from "./listParts";
import { ProjectSteps } from "./ProjectSteps";
import { AddRow, TableRow } from "./TableRow";
import { type Moves, useMoves } from "./useMoves";
import { type DropLine, useRowDrag } from "./useRowDrag";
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
  /**
   * Opens the page's way to add a record, to a group or (null) from the empty state;
   * `type` when it is not what the page adds: a step of a project's row.
   */
  onAdd?: (group: GroupOut | null, type?: "task") => void;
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

/** The column header's height, which the level-one group headers stick under. */
const HEADER_PX = 32;
/** The "Sort again" pill sits this far under the column header, and never above the pane's top 40. */
const PILL_GAP = 8;
const PILL_TOP = 40;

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
        className="relative h-full overflow-auto px-6 pb-20 [scrollbar-gutter:stable]"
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
  const { expanded, setExpanded } = layout;
  const scrollerRef = useRef<HTMLDivElement>(null);
  const avail = useContentWidth(scrollerRef);
  useScrollRestore(scrollerRef, "pane", avail !== null);
  const bodyId = useId();

  // Handlers through a ref, so rows stay memoized while the page renders new ones.
  const handlers = useRef({ hrefOf, onOpen, onAction });
  useLayoutEffect(() => {
    handlers.current = { hrefOf, onOpen, onAction };
  });
  const isFolded = (g: GroupOut) => layout.isFolded(read.group, g);
  /** Unfolds the group a row moves to from its menu, so it shows there. */
  const unfold = (key: string) => {
    const to = read.groups.find((g) => g.key === key);
    const top = read.groups.find((g) => g.key === (to?.parent_key ?? key));
    if (top && isFolded(top)) layout.setFolded(read.group, [top], false);
  };
  const moves = useMoves(scrollerRef, read, unfold);
  const { mover } = moves;
  const actions = useMemo<CellActions>(
    () => ({
      hrefOf: (link) => handlers.current.hrefOf(link),
      onOpen: (link) => handlers.current.onOpen(link),
      onAction: (row, action) => handlers.current.onAction(row, action),
      busy,
      expanded,
      onExpand: ({ id }) =>
        setExpanded((ids) =>
          ids.includes(id) ? ids.filter((i) => i !== id) : [...ids, id],
        ),
      mover,
    }),
    [busy, expanded, setExpanded, mover],
  );

  const resetKey = listKey(read);
  const [table, setTable] = useState<HTMLTableElement | null>(null);
  // Its rows drag while it shows its own order.
  const drags = read.reorders && !read.sorted_words;
  const drag = useRowDrag(scrollerRef, table, moves, drags);
  const order = useListOrder(read, moves, {
    isFolded,
    dragged: drag.dragged?.id,
  });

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

  // A change of what the table shows starts at the top, and a search says how many
  // rows it has. Where the pane holds `before` (a record page, the toolbar under its
  // body), the place stays, so the control in use stays in view.
  const shownKey = useRef(resetKey);
  const keepsPlace = Boolean(before);
  useLayoutEffect(() => {
    if (shownKey.current === resetKey) return;
    shownKey.current = resetKey;
    if (!keepsPlace) scrollerRef.current?.scrollTo({ top: 0 });
  }, [resetKey, keepsPlace]);

  // A group a link asks for: unfolded, and brought up under the column header, once.
  const revealed = useRef(false);
  useLayoutEffect(() => {
    const scroller = scrollerRef.current;
    const at = read.groups.findIndex((g) => g.key === reveal);
    if (revealed.current || at < 0 || !scroller) return;
    revealed.current = true;
    const group = read.groups[at];
    if (isFolded(group)) {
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

  // "Sort again": kept under the column header as the pane scrolls; from the pill,
  // focus goes to the first title in view.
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
    if (!refocus.current || moves.stale) return;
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
    moves.sortAgain();
  };

  // The next page loads once each time the foot scrolls near; while the foot stays in
  // view after a page lands, Load more is the way on.
  const footRef = useRef<HTMLTableRowElement>(null);
  // The foot is drawn once the pane is measured.
  useLoadOnReach(
    footRef,
    scrollerRef,
    avail !== null && !!read.next_cursor && !loadingMore && !loadMoreError,
    onLoadMore,
  );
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

  const sortOut = read.controls.sorts.find((s) => s.key === read.sort);
  const density = layout.density;
  const colSpan = visible.length;
  const lead = visible.find(isLead);

  const pill = moves.stale && (
    <button
      ref={pillRef}
      type="button"
      onClick={sortAgain}
      className="absolute left-1/2 z-[25] flex h-8 -translate-x-1/2 items-center gap-2 rounded-full border border-border bg-card px-3 text-sm font-medium text-foreground shadow-sm hover:bg-muted"
    >
      <ArrowDownUp aria-hidden className="size-4" />
      {W["sort_again.button"]}
    </button>
  );

  return (
    <CellActionsProvider value={actions}>
      <Pane scroller={scrollerRef} pill={pill}>
        {before}
        {!!error && (
          <RefreshBanner error={error} onRetry={onRetry} className="mb-2" />
        )}
        {read.sorted_words && (
          <SortedLine words={read.sorted_words} className="mb-2" />
        )}
        {avail !== null && (
          <table
            ref={setTable}
            onBlur={moves.onBlur}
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
                    <ListEmpty
                      read={read}
                      icon={emptyIcon}
                      addType={addType}
                      onAdd={onAdd}
                      size="compact"
                    />
                  </td>
                </tr>
              </tbody>
            ) : (
              <Groups
                groups={order.groups}
                columns={visible}
                leadWidth={lead ? widthShown(lead) : 0}
                expanded={lead ? expanded : []}
                density={density}
                openId={openId ?? null}
                bodyId={bodyId}
                isFolded={isFolded}
                onFold={(g, folded) =>
                  layout.setFolded(read.group, [g], folded)
                }
                onAdd={onAdd}
                groupFoot={groupFoot}
                moves={moves}
                drag={drag}
                off={read.reorders ? read.sorted_words : null}
              />
            )}
            {read.next_cursor && (
              <tfoot>
                <tr ref={footRef}>
                  <td colSpan={colSpan} className="h-10 bg-card px-2">
                    <LoadMore
                      loading={loadingMore}
                      error={loadMoreError}
                      onRetry={onLoadMore}
                      onPress={() => {
                        shownBefore.current = new Set(order.rows.map(rowId));
                        onLoadMore?.();
                      }}
                    />
                  </td>
                </tr>
              </tfoot>
            )}
          </table>
        )}
        {after}
        {drag.line && <DropMark line={drag.line} />}
      </Pane>
    </CellActionsProvider>
  );
}

/** The line where a dragged row would land, under the stuck headers. */
function DropMark({ line }: { line: DropLine }) {
  return (
    <div
      data-drop-line
      style={line}
      className="pointer-events-none absolute z-[5] -mt-px h-0.5 bg-primary"
    >
      <span className="absolute top-1/2 left-0 size-2 -translate-1/2 rounded-full border-2 border-primary bg-background" />
    </div>
  );
}

/** The groups as shown, each a body of its rows under its header; a folded group shows its header alone. */
function Groups({
  groups,
  columns,
  leadWidth,
  expanded,
  density,
  openId,
  bodyId,
  isFolded,
  onFold,
  onAdd,
  groupFoot,
  moves,
  drag: { dragged, taking },
  off,
}: {
  groups: TopGroup[];
  columns: ColumnOut[];
  /** The lead column's width in px; 0 with none. */
  leadWidth: number;
  /** The ids of the projects that show their steps. */
  expanded: string[];
  density: "compact" | "comfortable";
  openId: string | null;
  bodyId: string;
  isFolded: (group: GroupOut) => boolean;
  onFold: (group: GroupOut, folded: boolean) => void;
  onAdd?: HomeTableProps["onAdd"];
  groupFoot?: (group: GroupOut) => ReactNode;
  moves: Moves;
  drag: ReturnType<typeof useRowDrag>;
  /** Why rows that can be ordered do not drag now. */
  off: string | null;
}) {
  const colSpan = columns.length;
  const lead = leadWidth > 0;
  // The title's text starts after the lead and its cell padding.
  const indent = leadWidth + 8;

  // A body's id carries its group's place; a key need not be a valid id.
  const body = (at: number) => `${bodyId}-${at}`;
  const rowsOf = (rows: RowOut[]) =>
    rows.map((row) => (
      <Fragment key={row.id}>
        <TableRow
          row={row}
          columns={columns}
          open={row.id === openId}
          density={density}
          grip={off ?? !!row.can_drag}
          dimmed={row.id === dragged?.id || moves.leaving.includes(row.id)}
          taking={row.id === taking}
        />
        {row.has_children && expanded.includes(row.id) && (
          <ProjectSteps
            project={row}
            columns={columns}
            density={density}
            openId={openId}
            onAdd={onAdd && ((group) => onAdd(group, "task"))}
            moves={moves}
            off={off}
            dragged={dragged}
          />
        )}
      </Fragment>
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
  const addRow = (group: GroupOut, adds: boolean) =>
    adds &&
    onAdd && (
      <AddRow group={group} columns={columns} density={density} onAdd={onAdd} />
    );

  return groups.map(({ group, at, rows, adds, kids }) => {
    const folded = isFolded(group);
    const header = (
      <GroupHeader
        group={group}
        colSpan={colSpan}
        folded={folded}
        onToggle={() => onFold(group, !folded)}
        controls={kids ? kids.map((k) => body(k.at)).join(" ") : body(at)}
        taking={group.key === taking}
      />
    );
    if (!kids) {
      return (
        <tbody key={group.key} id={body(at)}>
          {header}
          {!folded && rowsOf(rows)}
          {!folded && addRow(group, adds)}
          {!folded && foot(group)}
        </tbody>
      );
    }
    const add = !folded && addRow(group, adds);
    return (
      <Fragment key={group.key}>
        <tbody>{header}</tbody>
        {!folded &&
          kids.map((kid) => (
            <tbody key={kid.group.key} id={body(kid.at)}>
              <SubGroupHeader
                group={kid.group}
                colSpan={colSpan}
                indent={indent}
                empty={kid.rows.length === 0}
                taking={kid.group.key === taking}
              />
              {rowsOf(kid.rows)}
              {addRow(kid.group, kid.adds)}
            </tbody>
          ))}
        {add && <tbody>{add}</tbody>}
      </Fragment>
    );
  });
}
