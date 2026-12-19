import { type ReactNode, useCallback, useState } from "react";
import { useLocation, useNavigate } from "react-router";
import { undoChange } from "@/api/generated/home/home";
import type {
  ActionOut,
  GroupOut,
  LinkOut,
  RowOut,
} from "@/api/generated/model";
import { Dialog } from "@/components/Dialog";
import { DismissForm, FileForm } from "@/components/home/CaptureForms";
import { PhoneList } from "@/components/home/phone/PhoneList";
import { RecordDialog } from "@/components/home/record/RecordDialog";
import { listPath, recordPath } from "@/components/home/record/record";
import {
  isStatusAction,
  useRecordWrite,
} from "@/components/home/record/useRecordWrite";
import {
  HomeTable,
  type HomeTableProps,
} from "@/components/home/table/HomeTable";
import {
  TableToolbar,
  type ToolbarControl,
} from "@/components/home/table/TableToolbar";
import { useIsMobile } from "@/hooks/useIsMobile";
import { undoWords, useUndoableWrite } from "@/hooks/useUndoableWrite";
import { W } from "@/lib/home-words";
import { HomeBody, usePanel } from "./HomeBody";

/** What a list's Add makes: an item type, a party or a place. */
export type AddType = keyof (typeof W)["shell.add_type"];

interface HomeListProps
  extends Pick<HomeTableProps, "emptyIcon" | "labelledBy" | "groupFoot"> {
  /** The read and its state, as `useHomeList` gives them. */
  list: Pick<
    HomeTableProps,
    "read" | "changing" | "error" | "loadingMore" | "loadMoreError"
  > & { refetch: () => void; loadMore?: () => void };
  /** Keys the table's stored columns and folds. */
  kind: string;
  /** The page's title in lowercase, which names the search box. */
  page: string;
  adds?: AddType;
  controls?: ToolbarControl[];
  /** The toolbar's line of the read's words. */
  note?: ReactNode;
  /** A record page's body above its work, in the one scroller; the toolbar follows it. */
  before?: ReactNode;
  after?: ReactNode;
}

/** A row's title, as its writes' subject. */
const titleOf = (row: RowOut) => row.cells?.title?.text ?? "";

/** What a dialog opened from the list acts on: an action of a row, or an Add. */
type Opened = { action: ActionOut; row: RowOut | null };

/** The Add of a list's group (or its empty state) as the action its dialog takes. */
function addAction(type: AddType, group: GroupOut | null): ActionOut {
  return {
    key: type === "place" ? "add_place" : "add_task",
    label: group?.add_label ?? W["shell.add"],
    defaults: { ...group?.add_defaults, type },
  };
}

/**
 * A Home list: the toolbar and the table in the page's body, with the record panel
 * beside it; on the phone the list of rows alone. A row opens its record in the panel
 * (on the phone, its page); a run's row opens Agent changes at its group. Its circle
 * and its Yes and No write through the one status write, Undo through the undo route;
 * File, Dismiss and Add open their dialog.
 */
export function HomeList({
  list,
  kind,
  page,
  labelledBy,
  emptyIcon,
  adds,
  controls,
  note,
  before,
  after,
  groupFoot,
}: HomeListProps) {
  const phone = useIsMobile();
  const panel = usePanel();
  const navigate = useNavigate();
  const reveal = (useLocation().state as { reveal?: string } | null)?.reveal;
  const write = useRecordWrite();
  const [opened, setOpened] = useState<Opened | null>(null);
  const undo = useUndoableWrite<{ row: RowOut; id: string }>({
    write: async ({ row, id }) => ({
      words: await undoWords(() => undoChange(id), titleOf(row)),
    }),
    words: ({ row }) => titleOf(row),
    subject: ({ row }) => titleOf(row),
  });

  const { busy: statusBusy } = write;
  const { sending: undoing } = undo;
  const busy = useCallback(
    (row: RowOut, action: ActionOut) =>
      action.key === "undo"
        ? undoing?.id === action.target_id
        : statusBusy(action.target_id ?? row.id, action),
    [statusBusy, undoing],
  );
  const onAction = (row: RowOut, action: ActionOut) => {
    const id = action.target_id ?? row.id;
    if (isStatusAction(action)) {
      void write.run({ action, id, title: titleOf(row) });
    } else if (action.key === "undo") {
      void undo.run({ row, id });
    } else {
      setOpened({ action, row });
    }
  };
  const onOpen = (link: LinkOut) => {
    if (link.kind !== "review") panel.open(link);
    else navigate(listPath("review", {}), { state: { reveal: link.group } });
  };
  const capture = opened?.row && {
    id: opened.action.target_id ?? opened.row.id,
    text: opened.row.cells?.title?.title ?? titleOf(opened.row),
  };
  const close = () => setOpened(null);

  const shared = {
    read: list.read,
    kind,
    error: list.error,
    onRetry: list.refetch,
    changing: list.changing,
    hrefOf: (link: LinkOut) =>
      recordPath(link) ??
      (link.kind === "review" ? listPath("review", {}) : ""),
    onOpen,
    onAction,
    busy,
    onAdd:
      adds &&
      ((group: GroupOut | null) =>
        setOpened({ action: addAction(adds, group), row: null })),
    addType: adds && W["shell.add_type"][adds],
    emptyIcon,
    onLoadMore: list.loadMore,
    loadingMore: list.loadingMore,
    loadMoreError: list.loadMoreError,
    after,
    groupFoot,
  };
  const toolbar = (
    <TableToolbar
      read={list.read}
      kind={kind}
      page={page}
      controls={controls}
      note={note}
    />
  );
  return (
    <>
      {phone ? (
        <PhoneList {...shared} note={note} />
      ) : (
        <>
          {!before && toolbar}
          <HomeBody>
            <HomeTable
              {...shared}
              openId={panel.link?.id ?? null}
              labelledBy={labelledBy}
              before={
                before && (
                  <>
                    {before}
                    <div className="-mx-6 mt-2">{toolbar}</div>
                  </>
                )
              }
              reveal={reveal}
            />
          </HomeBody>
        </>
      )}
      <Dialog
        open={opened !== null}
        onClose={close}
        title={opened?.action.label ?? ""}
      >
        {opened &&
          (capture && opened.action.key === "file" ? (
            <FileForm capture={capture} onDone={close} />
          ) : capture && opened.action.key === "dismiss" ? (
            <DismissForm capture={capture} onDone={close} />
          ) : (
            <RecordDialog record={null} action={opened.action} onDone={close} />
          ))}
      </Dialog>
    </>
  );
}
