import { ArrowDownUp, ArrowUpDown, Plus } from "lucide-react";
import { Fragment, type ReactNode, useId, useRef } from "react";
import type { GroupOut, ListResponse, RowOut } from "@/api/generated/model";
import { Button } from "@/components/Button";
import { ExpandChevron } from "@/components/ExpandChevron";
import {
  RecordRow,
  TOUCH_MARK,
  TOUCH_ROW,
} from "@/components/home/record/RecordRow";
import {
  type CellActions,
  CellActionsProvider,
  Diamond,
  RowDoneCircle,
  renderCell,
  rowTitle,
} from "@/components/home/table/cells";
import { SUB_GROUP_CLASS } from "@/components/home/table/GroupHeader";
import {
  GroupLabel,
  groupColorClasses,
} from "@/components/home/table/GroupLabel";
import type { HomeTableProps } from "@/components/home/table/HomeTable";
import {
  ListEmpty,
  LoadMore,
  NEVER_BUSY,
  NoRowsYet,
  RefreshBanner,
  SortedLine,
  useListOrder,
  useLoadOnReach,
} from "@/components/home/table/listParts";
import { MoveMenu } from "@/components/home/table/MoveMenu";
import { rowMoves } from "@/components/home/table/reorder";
import { useMoves } from "@/components/home/table/useMoves";
import { useTableLayout } from "@/components/home/table/useTableLayout";
import { PersonAvatar } from "@/components/PersonAvatar";
import { useSearchParamList } from "@/hooks/useSearchParam";
import { cn } from "@/lib/cn";
import { W } from "@/lib/home-words";

type PhoneListProps = Pick<
  HomeTableProps,
  | "read"
  | "kind"
  | "error"
  | "onRetry"
  | "changing"
  | "onAction"
  | "busy"
  | "onAdd"
  | "addType"
  | "emptyIcon"
  | "onLoadMore"
  | "loadingMore"
  | "loadMoreError"
  | "after"
  | "groupFoot"
> & {
  /** A line of the read's words over the list. */
  note?: ReactNode;
};

/**
 * A Home list read on the phone: the same read and order as the table, as groups of
 * rows that fold, with the Add rows and the next page. It draws no columns: a row's
 * meta line carries its status.
 */
export function PhoneList(props: PhoneListProps) {
  if (props.read) return <LoadedList {...props} read={props.read} />;
  return (
    <div className="px-4 py-2">
      <NoRowsYet error={props.error} onRetry={props.onRetry} />
    </div>
  );
}

function LoadedList({
  read,
  kind,
  error,
  onRetry,
  changing = false,
  onAction,
  busy = NEVER_BUSY,
  onAdd,
  addType,
  emptyIcon,
  onLoadMore,
  loadingMore = false,
  loadMoreError,
  after,
  groupFoot,
  note,
}: PhoneListProps & { read: ListResponse }) {
  const layout = useTableLayout(kind);
  const bodyId = useId();
  const [filters, setFilters] = useSearchParamList("filter");
  const listRef = useRef<HTMLDivElement>(null);
  const moves = useMoves(listRef, read);
  const order = useListOrder(read, moves, {
    isFolded: (g) => layout.isFolded(read.group, g),
  });
  const footRef = useRef<HTMLDivElement>(null);
  useLoadOnReach(
    footRef,
    null,
    !!read.next_cursor && !loadingMore && !loadMoreError,
    onLoadMore,
  );

  const actions: CellActions = { onAction, busy, mover: moves.mover };

  const row = (r: RowOut) => {
    const steps = r.can_drag && rowMoves(r, order.drawn);
    const moves = !!steps && !!(steps.up.move ?? steps.down.move);
    return <PhoneRow key={r.id} row={r} moves={moves} />;
  };
  const addRow = (group: GroupOut, adds: boolean) =>
    adds &&
    onAdd && (
      <li className={TOUCH_ROW}>
        <span className={TOUCH_MARK}>
          <Plus aria-hidden className="size-5 text-muted-foreground" />
        </span>
        <button
          type="button"
          onClick={() => onAdd(group)}
          className="flex min-w-0 flex-1 items-center self-stretch rounded-sm text-left text-base text-muted-foreground focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-ring"
        >
          <span className="truncate">{group.add_label}</span>
        </button>
      </li>
    );

  return (
    <CellActionsProvider value={actions}>
      <div
        ref={listRef}
        aria-busy={changing || undefined}
        className={cn(
          // A moved row comes into view clear of the tabs and the toast.
          "transition-opacity duration-150 [&_li]:scroll-mb-32",
          changing && "opacity-60 delay-150",
        )}
      >
        {note && (
          <p className="px-4 pb-2 text-sm text-muted-foreground">{note}</p>
        )}
        {!!error && (
          <RefreshBanner
            error={error}
            onRetry={onRetry}
            className="mx-4 mb-2"
          />
        )}
        {read.sorted_words && (
          <SortedLine words={read.sorted_words} className="mx-4 mb-2" />
        )}
        {filters.length > 0 && order.rows.length > 0 && (
          <Button
            variant="quiet"
            onClick={() => setFilters([])}
            className="mx-4 mb-2 min-h-11"
          >
            {W["filter.clear"]}
          </Button>
        )}
        {moves.stale && (
          <Button
            variant="quiet"
            icon={<ArrowDownUp aria-hidden className="size-4" />}
            onClick={moves.sortAgain}
            className="mx-4 mb-2 min-h-11 gap-2"
          >
            {W["sort_again.button"]}
          </Button>
        )}
        {order.rows.length === 0 ? (
          <div className="px-4">
            <ListEmpty
              read={read}
              icon={emptyIcon}
              addType={addType}
              onAdd={onAdd}
            />
          </div>
        ) : (
          order.groups.map(({ group, at, rows, adds, kids }) => {
            const folded = layout.isFolded(read.group, group);
            const id = `${bodyId}-${at}`;
            const foot = groupFoot?.(group);
            return (
              <section key={group.key}>
                <PhoneGroupHeader
                  group={group}
                  folded={folded}
                  controls={id}
                  onToggle={() =>
                    layout.setFolded(read.group, [group], !folded)
                  }
                />
                {!folded && (
                  <div id={id}>
                    {kids ? (
                      kids.map((kid) => (
                        <Fragment key={kid.group.key}>
                          <p className={cn("px-4", SUB_GROUP_CLASS)}>
                            {kid.group.label}
                          </p>
                          <ul aria-label={kid.group.label}>
                            {kid.rows.map(row)}
                            {addRow(kid.group, kid.adds)}
                          </ul>
                        </Fragment>
                      ))
                    ) : (
                      <ul aria-label={group.label}>
                        {rows.map(row)}
                        {addRow(group, adds)}
                      </ul>
                    )}
                    {kids && adds && <ul>{addRow(group, adds)}</ul>}
                    {foot && <p className="px-4 py-3 text-sm">{foot}</p>}
                  </div>
                )}
              </section>
            );
          })
        )}
        {read.next_cursor && (
          <div
            ref={footRef}
            className="flex min-h-14 items-center px-4 text-sm"
          >
            <LoadMore
              loading={loadingMore}
              error={loadMoreError}
              onRetry={onLoadMore}
              onPress={() => onLoadMore?.()}
            />
          </div>
        )}
        {after}
      </div>
    </CellActionsProvider>
  );
}

/** A group's header: the whole band is the fold button, its name and count over its meta. */
function PhoneGroupHeader({
  group,
  folded,
  controls,
  onToggle,
}: {
  group: GroupOut;
  folded: boolean;
  controls: string;
  onToggle: () => void;
}) {
  return (
    <button
      type="button"
      aria-expanded={!folded}
      aria-controls={folded ? undefined : controls}
      onClick={onToggle}
      className={cn(
        "flex min-h-12 w-full min-w-0 flex-col border-b-2 px-4 pt-4 pb-2 text-left focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-ring",
        groupColorClasses(group.color).border,
      )}
    >
      <span className="flex min-h-8 min-w-0 items-center gap-2">
        <ExpandChevron expanded={!folded} />
        <GroupLabel
          label={group.label}
          count={group.count}
          color={group.color}
          isNow={group.is_now}
        />
      </span>
      {group.meta && (
        <span className="truncate text-sm text-muted-foreground">
          {group.meta}
        </span>
      )}
    </button>
  );
}

/** A row's mark: a task's done circle, a decision's diamond, a person's or place's avatar. */
function PhoneMark({ row }: { row: RowOut }) {
  const avatar = row.cells?.title?.avatar;
  if (row.type === "task") {
    return <RowDoneCircle row={row} size={24} hit="touch" />;
  }
  if (row.type === "decision") return <Diamond done={!!row.done} size="md" />;
  if (avatar) return <PersonAvatar size="sm" avatar={avatar} />;
  return null;
}

/**
 * One row: its mark, its title over its meta (the link to its record), and its trail:
 * a project's progress, an action cell's buttons, and Move where it `moves` up or down.
 */
function PhoneRow({ row, moves }: { row: RowOut; moves: boolean }) {
  const cells = row.cells ?? {};
  const progress = cells.progress?.progress?.words;
  const buttons = !!cells.actions?.actions?.length;
  return (
    <RecordRow
      size="touch"
      rowId={row.id}
      link={row.link ?? undefined}
      mark={<PhoneMark row={row} />}
      title={rowTitle(row)}
      done={!!row.done}
      bold={row.type === "project"}
      meta={row.meta}
      status={cells.status}
      trail={
        (progress || buttons || moves) && (
          <>
            {progress && (
              <span className="text-xs tabular-nums text-muted-foreground">
                {progress}
              </span>
            )}
            {buttons &&
              renderCell(cells.actions, row, "table", { kind: "actions" })}
            {moves && (
              <MoveMenu
                row={row}
                touch
                trigger={<ArrowUpDown aria-hidden className="size-4" />}
                triggerClassName="-my-2 -mr-2 flex size-11 items-center justify-center rounded-lg text-muted-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
              />
            )}
          </>
        )
      }
    />
  );
}
