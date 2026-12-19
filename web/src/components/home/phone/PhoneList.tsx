import { ArrowDownUp, Plus } from "lucide-react";
import { Fragment, type ReactNode, useId, useRef } from "react";
import { errorText } from "@/api/client";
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
  renderCell,
  useCellActions,
} from "@/components/home/table/cells";
import { DoneCircle } from "@/components/home/table/DoneCircle";
import {
  GroupLabel,
  groupColorClasses,
} from "@/components/home/table/GroupLabel";
import type { HomeTableProps } from "@/components/home/table/HomeTable";
import {
  ListEmpty,
  LoadMore,
  listKey,
  RefreshBanner,
  SortedLine,
  shownGroups,
  useListAnnounce,
  useLoadOnReach,
} from "@/components/home/table/listParts";
import { useTableLayout } from "@/components/home/table/useTableLayout";
import { InlineError } from "@/components/InlineError";
import { InlineLoading } from "@/components/PageStates";
import { PersonAvatar } from "@/components/PersonAvatar";
import { useAnnounce } from "@/hooks/useAnnounce";
import { useSearchParamList } from "@/hooks/useSearchParam";
import { SORT_AGAIN, useStableOrder } from "@/hooks/useStableOrder";
import { cn } from "@/lib/cn";
import { W } from "@/lib/home-words";

export type PhoneListProps = Pick<
  HomeTableProps,
  | "read"
  | "kind"
  | "error"
  | "onRetry"
  | "changing"
  | "hrefOf"
  | "onOpen"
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

const rowId = (row: RowOut) => row.id;
const rowGroup = (row: RowOut) => row.group_key;
const NEVER_BUSY = () => false;

/**
 * A Home list read on the phone: the same read and order as the table, as groups of
 * rows that fold, with the Add rows and the next page. It draws no columns: a row's
 * meta line carries its status.
 */
export function PhoneList(props: PhoneListProps) {
  if (props.read) return <LoadedList {...props} read={props.read} />;
  return (
    <div className="px-4 py-2">
      {props.error ? (
        <InlineError onRetry={props.onRetry}>
          {errorText(props.error, W["state.error"])}
        </InlineError>
      ) : (
        <InlineLoading quiet label={W["state.loading_name"]} />
      )}
    </div>
  );
}

function LoadedList({
  read,
  kind,
  error,
  onRetry,
  changing = false,
  hrefOf,
  onOpen,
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
  const announce = useAnnounce();
  const layout = useTableLayout(kind);
  const bodyId = useId();
  const [filters, setFilters] = useSearchParamList("filter");
  const order = useStableOrder(read.rows, {
    id: rowId,
    resetKey: listKey(read),
    group: rowGroup,
  });
  useListAnnounce(read, order.stale);
  const footRef = useRef<HTMLDivElement>(null);
  useLoadOnReach(
    footRef,
    null,
    !!read.next_cursor && !loadingMore && !loadMoreError,
    onLoadMore,
  );

  const actions: CellActions = { hrefOf, onOpen, onAction, busy };

  const row = (r: RowOut) => <PhoneRow key={r.id} row={r} />;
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
          className="flex min-h-11 min-w-0 flex-1 items-center rounded-sm text-left text-base text-muted-foreground focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-ring"
        >
          <span className="truncate">{group.add_label}</span>
        </button>
      </li>
    );

  return (
    <CellActionsProvider value={actions}>
      <div
        aria-busy={changing || undefined}
        className={cn(
          "transition-opacity duration-150",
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
        {filters.length > 0 && (
          <Button
            variant="quiet"
            onClick={() => setFilters([])}
            className="mx-4 mb-2 min-h-11"
          >
            {W["filter.clear"]}
          </Button>
        )}
        {order.stale && (
          <Button
            variant="quiet"
            icon={<ArrowDownUp aria-hidden className="size-4" />}
            onClick={() => {
              order.sortAgain();
              announce(W["say.sorted_again"]);
            }}
            className="mx-4 mb-2 min-h-11 gap-2"
          >
            {SORT_AGAIN}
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
          shownGroups(read, order.rows, order.groupOf).map(
            ({ group, at, rows, adds, kids }) => {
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
                            <p className="px-4 pt-2.5 pb-1 text-[11px] font-bold uppercase tracking-wider text-muted-foreground">
                              {kid.group.label}
                              <span className="ml-2 font-medium tracking-normal tabular-nums">
                                {kid.group.count}
                              </span>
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
            },
          )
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

/** A group's header: one full-width fold button with its name and count, then its meta. */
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
    <div
      className={cn(
        "border-b-2 px-4 pt-4 pb-2",
        groupColorClasses(group.color).border,
      )}
    >
      <button
        type="button"
        aria-expanded={!folded}
        aria-controls={folded ? undefined : controls}
        onClick={onToggle}
        className="flex min-h-8 w-full min-w-0 items-center gap-2 rounded-md text-left"
      >
        <ExpandChevron expanded={!folded} />
        <GroupLabel
          label={group.label}
          count={group.count}
          color={group.color}
          isNow={group.is_now}
        />
      </button>
      {group.meta && (
        <p className="truncate text-sm text-muted-foreground">{group.meta}</p>
      )}
    </div>
  );
}

/** A row's mark: a task's done circle, a decision's diamond, a person's or place's avatar. */
function PhoneMark({ row }: { row: RowOut }) {
  const actions = useCellActions();
  const title = row.cells?.title;
  if (row.type === "task") {
    const toggle = row.toggle;
    return (
      <DoneCircle
        size={24}
        hit="touch"
        done={!!row.done}
        title={title?.text ?? ""}
        pending={!!toggle && !!actions?.busy(row, toggle)}
        toggle={
          toggle && actions
            ? { label: toggle.label, run: () => actions.onAction(row, toggle) }
            : undefined
        }
      />
    );
  }
  if (row.type === "decision") return <Diamond done={!!row.done} size="md" />;
  if (title?.avatar) return <PersonAvatar size="sm" avatar={title.avatar} />;
  return null;
}

/**
 * One row: its mark, its title over its meta (the link to its record), and its trail:
 * a project's progress, an action cell's buttons.
 */
function PhoneRow({ row }: { row: RowOut }) {
  const cells = row.cells ?? {};
  const progress = cells.progress?.progress?.words;
  const buttons = !!cells.actions?.actions?.length;
  return (
    <RecordRow
      size="touch"
      rowId={row.id}
      link={row.link ?? undefined}
      mark={<PhoneMark row={row} />}
      title={cells.title?.text ?? ""}
      done={!!row.done}
      bold={row.type === "project"}
      meta={row.meta}
      status={cells.status}
      trail={
        (progress || buttons) && (
          <>
            {progress && (
              <span className="text-xs tabular-nums text-muted-foreground">
                {progress}
              </span>
            )}
            {buttons &&
              renderCell(cells.actions, row, "table", { kind: "actions" })}
          </>
        )
      }
    />
  );
}
