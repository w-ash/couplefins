import { Plus } from "lucide-react";
import {
  createContext,
  type MouseEvent,
  type ReactNode,
  useContext,
} from "react";
import type {
  ActionOut,
  CellKind,
  CellOut,
  ColumnOut,
  LinkOut,
  ProgressOut,
  RowOut,
  Tone,
} from "@/api/generated/model";
import { Button } from "@/components/Button";
import { PersonAvatar } from "@/components/PersonAvatar";
import { ProgressBar } from "@/components/ProgressBar";
import { ToneBadge } from "@/components/ToneBadge";
import { cn } from "@/lib/cn";
import { W } from "@/lib/home-words";
import { DoneCircle } from "./DoneCircle";

/** Where a cell renders: one line in a table row, or a wrapping value in a record's field. */
export type CellFrame = "table" | "field";

/** What a cell's controls do, given by the list around it. */
export interface CellActions {
  /** The address of a row's record, for its title link. */
  hrefOf: (link: LinkOut) => string;
  onOpen: (link: LinkOut) => void;
  /** Runs an action the read sends: a row's toggle, or an action cell's button. */
  onAction: (row: RowOut, action: ActionOut) => void;
}

const CellActionsContext = createContext<CellActions | null>(null);
/** Gives the cells inside it their controls' handlers. */
export const CellActionsProvider = CellActionsContext.Provider;
/** The handlers of the list around a cell, if any. */
export const useCellActions = () => useContext(CellActionsContext);

/** Words in a tone's text color. */
const TONE_TEXT: Record<Tone, string> = {
  primary: "text-primary-muted-foreground",
  warning: "text-warning-muted-foreground",
  destructive: "text-destructive-muted-foreground",
  muted: "text-muted-foreground",
};

/** Links, buttons and handles in a clipping cell draw their focus ring inside. */
export const INSET_FOCUS = "focus-visible:outline-offset-[-2px]";

/** The full words of a cell, as its title where it may be cut. */
export function cellWords(cell: CellOut | undefined): string | undefined {
  if (!cell?.text) return undefined;
  return (
    cell.title ?? (cell.detail ? `${cell.text} · ${cell.detail}` : cell.text)
  );
}

/** The row's title, as the object in its controls' names. */
function rowTitle(row: RowOut): string {
  return row.cells?.title?.text ?? "";
}

/** One line that cuts with an ellipsis in a table, and wraps in a field. */
function line(frame: CellFrame) {
  return frame === "table" ? "block min-w-0 truncate" : "min-w-0 break-words";
}

function Detail({ cell }: { cell: CellOut }) {
  return cell.detail ? (
    <span className="text-muted-foreground"> · {cell.detail}</span>
  ) : null;
}

/** A cell's words and its detail as one line, which cuts at its end. */
function Words({
  cell,
  frame,
  className,
}: {
  cell: CellOut;
  frame: CellFrame;
  className?: string;
}) {
  return (
    <span className={cn(line(frame), className)}>
      {cell.text}
      <Detail cell={cell} />
    </span>
  );
}

/** A bar and its figures, as a row's progress or a group's. */
export function Progress({ progress }: { progress: ProgressOut }) {
  return (
    <span className="flex min-w-0 items-center gap-2">
      <span aria-hidden className="min-w-0 flex-1">
        <ProgressBar size="sm" pct={progress.percent} />
      </span>
      <span className="shrink-0 text-xs tabular-nums text-muted-foreground">
        {progress.words}
      </span>
    </span>
  );
}

/** A row's mark: a task's done circle, with its toggle as sent; a decision's diamond; else nothing. */
function LeadMark({ row }: { row: RowOut }) {
  const actions = useCellActions();
  if (row.type === "task") {
    const toggle = row.toggle;
    return (
      <DoneCircle
        size={18}
        done={!!row.done}
        title={rowTitle(row)}
        toggle={
          toggle && actions
            ? { label: toggle.label, run: () => actions.onAction(row, toggle) }
            : undefined
        }
      />
    );
  }
  if (row.type === "decision") {
    return (
      <span className="flex size-6 items-center justify-center">
        <span
          aria-hidden
          className={cn(
            "size-[11px] rotate-45 rounded-xs border-[1.5px]",
            row.done ? "border-primary bg-primary" : "border-warning",
          )}
        />
        <span className="sr-only">{W["table.decision"]}</span>
      </span>
    );
  }
  return null;
}

/** The mark of an Add row, in the lead's slot. */
export function AddMark() {
  return (
    <span className="flex size-6 shrink-0 items-center justify-center">
      <Plus aria-hidden className="size-4 text-muted-foreground" />
    </span>
  );
}

function Title({
  cell,
  row,
  frame,
}: {
  cell: CellOut;
  row: RowOut;
  frame: CellFrame;
}) {
  const actions = useCellActions();
  const words = frame === "table" ? cellWords(cell) : undefined;
  const look = cn(
    line(frame),
    row.done
      ? "font-normal text-muted-foreground"
      : row.type === "project"
        ? "font-bold text-foreground"
        : "font-medium text-foreground",
  );
  const link = row.link;
  const open = (e: MouseEvent) => {
    if (!link || e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
    e.preventDefault();
    actions?.onOpen(link);
  };
  return (
    <span className="flex min-w-0 items-center gap-2">
      {cell.avatar && <PersonAvatar size="xs" avatar={cell.avatar} />}
      {link && actions ? (
        <a
          href={actions.hrefOf(link)}
          onClick={open}
          title={words}
          className={cn(
            look,
            "-mx-1 rounded-sm px-1 leading-6 decoration-input underline-offset-2 hover:underline",
            INSET_FOCUS,
          )}
        >
          {cell.text}
        </a>
      ) : (
        <span title={words} className={look}>
          {cell.text}
        </span>
      )}
      {cell.detail && (
        <span className="-ml-2 shrink-0 whitespace-pre">
          <Detail cell={cell} />
        </span>
      )}
    </span>
  );
}

function Actions({
  cell,
  row,
  frame,
}: {
  cell: CellOut;
  row: RowOut;
  frame: CellFrame;
}) {
  const actions = useCellActions();
  const buttons = (cell.actions ?? []).slice(0, 2);
  if (buttons.length === 0) {
    return cell.text ? (
      <Words cell={cell} frame={frame} className="text-muted-foreground" />
    ) : null;
  }
  return (
    <span className="flex items-center gap-1.5">
      {buttons.map((action) => (
        <Button
          key={action.key}
          variant="secondary"
          size="compact"
          aria-label={W["row.action_name"](action.label, rowTitle(row))}
          onClick={() => actions?.onAction(row, action)}
          className="focus-visible:ring-offset-0"
        >
          {action.label}
        </Button>
      ))}
    </span>
  );
}

/** A person or firm: their avatar, or an empty one for no one, then the words. */
function Who({ cell, frame }: { cell: CellOut; frame: CellFrame }) {
  return (
    <span className="flex min-w-0 items-center gap-2">
      {cell.avatar ? (
        <PersonAvatar size="xs" avatar={cell.avatar} />
      ) : (
        <span
          aria-hidden
          className="size-5.5 shrink-0 rounded-full border border-dashed border-muted-foreground"
        />
      )}
      <Words
        cell={cell}
        frame={frame}
        className={cell.tone ? TONE_TEXT[cell.tone] : "text-foreground"}
      />
    </span>
  );
}

type Renderer = (
  cell: CellOut,
  row: RowOut,
  frame: CellFrame,
  align: ColumnOut["align"],
) => ReactNode;

/** The one map from a cell to its markup, for every frame. */
const CELL_RENDERERS: Record<CellKind, Renderer> = {
  check: (_cell, row) => <LeadMark row={row} />,
  title: (cell, row, frame) => <Title cell={cell} row={row} frame={frame} />,
  status: (cell) =>
    cell.text ? (
      <ToneBadge tone={cell.tone ?? "muted"}>{cell.text}</ToneBadge>
    ) : null,
  who: (cell, _row, frame) => <Who cell={cell} frame={frame} />,
  date: (cell, _row, frame) => (
    <Words
      cell={cell}
      frame={frame}
      className={cn(
        "tabular-nums",
        cell.tone === "destructive"
          ? "font-semibold text-destructive-muted-foreground"
          : cell.tone === "warning"
            ? TONE_TEXT.warning
            : "text-foreground",
      )}
    />
  ),
  text: (cell, _row, frame) => (
    <Words
      cell={cell}
      frame={frame}
      className={TONE_TEXT[cell.tone ?? "muted"]}
    />
  ),
  progress: (cell) =>
    cell.progress ? <Progress progress={cell.progress} /> : null,
  count: (cell, _row, frame, align) => (
    <Words
      cell={cell}
      frame={frame}
      className={cn("tabular-nums", align === "end" && "text-right")}
    />
  ),
  actions: (cell, row, frame) => (
    <Actions cell={cell} row={row} frame={frame} />
  ),
};

/** A field's kind when no column names it: from what its cell holds. */
function kindOf(cell: CellOut): CellKind {
  if (cell.progress) return "progress";
  if (cell.actions?.length) return "actions";
  if (cell.avatar) return "who";
  return "text";
}

/** Whether a cell has anything to show. */
function hasValue(cell: CellOut | undefined, kind: CellKind): boolean {
  if (kind === "check") return true;
  return !!(
    cell &&
    (cell.text || cell.progress || cell.actions?.length || cell.avatar)
  );
}

/**
 * A cell's markup: in a table by its column, in a record's field by what it holds.
 * A cell with no value is nothing in a table and a muted dash in a field.
 */
export function renderCell(
  cell: CellOut | undefined,
  row: RowOut,
  frame: CellFrame,
  column?: Pick<ColumnOut, "kind" | "align">,
): ReactNode {
  const kind = column?.kind ?? (cell ? kindOf(cell) : "text");
  if (!hasValue(cell, kind)) {
    return frame === "field" ? (
      <span className="text-muted-foreground">{W["record.empty_value"]}</span>
    ) : null;
  }
  return CELL_RENDERERS[kind](cell ?? {}, row, frame, column?.align ?? "start");
}
