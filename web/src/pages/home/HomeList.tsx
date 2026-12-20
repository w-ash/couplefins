import {
  type ReactNode,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { useLocation, useNavigate } from "react-router";
import { undoChange } from "@/api/generated/home/home";
import type { ActionOut, LinkOut, RowOut } from "@/api/generated/model";
import { Dialog } from "@/components/Dialog";
import { AddDialog } from "@/components/home/AddDialog";
import { DismissForm, FileForm } from "@/components/home/CaptureForms";
import { PhoneList } from "@/components/home/phone/PhoneList";
import { listPath, recordPath } from "@/components/home/record/record";
import {
  isWriteAction,
  useRecordWrite,
} from "@/components/home/record/useRecordWrite";
import { ROW_TITLES, rowTitle } from "@/components/home/table/cells";
import {
  HomeTable,
  type HomeTableProps,
} from "@/components/home/table/HomeTable";
import {
  TableToolbar,
  type ToolbarControl,
} from "@/components/home/table/TableToolbar";
import { useIsMobile } from "@/hooks/useIsMobile";
import { useKeepFocusIn } from "@/hooks/useKeepFocus";
import { undoWords, useUndoableWrite } from "@/hooks/useUndoableWrite";
import { HomeBody, usePanel } from "./HomeBody";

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
  controls?: ToolbarControl[];
  /** The toolbar's line of the read's words. */
  note?: ReactNode;
  /** A record page's body above its work, in the one scroller; the toolbar follows it. */
  before?: ReactNode;
  after?: ReactNode;
}

/** A row's action that opens its dialog. */
type Opened = { action: ActionOut; row: RowOut };

/**
 * A Home list: the toolbar and the table in the page's body, with the record panel
 * beside it; on the phone the list of rows alone. A row opens its record in the panel
 * (on the phone, its page); a run's row opens Agent changes at its group. Its circle
 * and its Yes and No write through the one record write, Undo through the undo route;
 * File and Dismiss open their dialog, as an Add that asks does. When a row's action
 * takes the row away, focus goes to the next row's title, else the previous row's, else
 * the list's heading.
 */
export function HomeList({
  list,
  kind,
  page,
  labelledBy,
  emptyIcon,
  controls,
  note,
  before,
  after,
  groupFoot,
}: HomeListProps) {
  const phone = useIsMobile();
  const panel = usePanel();
  const navigate = useNavigate();
  const location = useLocation();
  // A run's row asks for its group once: the entry's state drops the ask, so Back or a
  // reload returns to the saved place.
  const asked = (location.state as { reveal?: string } | null)?.reveal;
  const [reveal] = useState(asked);
  useEffect(() => {
    if (!asked) return;
    const state = { ...(location.state as object), reveal: undefined };
    navigate(location, { replace: true, state });
  }, [asked, location, navigate]);
  const write = useRecordWrite();
  const box = useRef<HTMLDivElement>(null);
  const heading = useMemo(
    () => ({
      get current() {
        return labelledBy ? document.getElementById(labelledBy) : null;
      },
    }),
    [labelledBy],
  );
  useKeepFocusIn(box, heading, ROW_TITLES);
  const [opened, setOpened] = useState<Opened | null>(null);
  const undo = useUndoableWrite<{ row: RowOut; id: string }>({
    write: async ({ row, id }) => ({
      words: (await undoWords(() => undoChange(id), rowTitle(row))).words,
    }),
    words: ({ row }) => rowTitle(row),
    subject: ({ row }) => rowTitle(row),
    key: ({ id }) => id,
  });

  const { busy: writing } = write;
  const { sending: undoing } = undo;
  const busy = useCallback(
    (row: RowOut, action: ActionOut) =>
      action.key === "undo"
        ? undoing.some((u) => u.id === action.target_id)
        : writing(action.target_id ?? row.id, action),
    [writing, undoing],
  );
  const onAction = (row: RowOut, action: ActionOut) => {
    const id = action.target_id ?? row.id;
    if (isWriteAction(action)) {
      void write.act(action, { id, title: rowTitle(row) });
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
  const capture = opened && {
    id: opened.action.target_id ?? opened.row.id,
    text: opened.row.cells?.title?.title ?? rowTitle(opened.row),
  };
  const close = () => setOpened(null);

  const shared = {
    read: list.read,
    kind,
    error: list.error,
    onRetry: list.refetch,
    changing: list.changing,
    onAction,
    busy,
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
  // The rows and their dialogs, in the box whose focus is kept; the panel is outside it.
  const kept = (rows: ReactNode) => (
    <div ref={box} className="contents">
      <AddDialog>{rows}</AddDialog>
      <Dialog
        open={opened !== null}
        onClose={close}
        title={opened?.action.label ?? ""}
      >
        {capture &&
          (opened.action.key === "file" ? (
            <FileForm capture={capture} onDone={close} />
          ) : (
            <DismissForm capture={capture} onDone={close} />
          ))}
      </Dialog>
    </div>
  );
  if (phone) return kept(<PhoneList {...shared} note={note} />);
  return (
    <>
      {!before && toolbar}
      <HomeBody>
        {kept(
          <HomeTable
            {...shared}
            hrefOf={(link) =>
              recordPath(link) ??
              (link.kind === "review" ? listPath("review", {}) : "")
            }
            onOpen={onOpen}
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
          />,
        )}
      </HomeBody>
    </>
  );
}
