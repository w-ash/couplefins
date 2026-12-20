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
import { ExpandChevron } from "@/components/ExpandChevron";
import { PersonAvatar } from "@/components/PersonAvatar";
import { ProgressBar } from "@/components/ProgressBar";
import { ToneBadge } from "@/components/ToneBadge";
import { cn } from "@/lib/cn";
import { W } from "@/lib/home-words";
import { INSET_FOCUS } from "@/lib/input-styles";
import { type CellFrame, Editor } from "../edit/Editor";
import { BusyButton } from "../record/RecordActions";
import { RecordLinkText } from "../record/RecordLinkText";
import { isPlainClick } from "../record/record";
import type { RecordRef } from "../record/useRecordWrite";
import { DoneCircle } from "./DoneCircle";
import type { RowMover } from "./useMoves";

/** What a cell's controls do, given by the list around it. */
export interface CellActions {
  /** The address of a row's record, for its title link; the phone's rows open by their own link. */
  hrefOf?: (link: LinkOut) => string;
  onOpen?: (link: LinkOut) => void;
  /** Runs an action the read sends: a row's toggle, or an action cell's button. */
  onAction: (row: RowOut, action: ActionOut) => void;
  /** Whether a row's action is being sent. */
  busy: (row: RowOut, action: ActionOut) => boolean;
  /** The ids of the projects that show their steps, and the way to show or hide one's. */
  expanded?: string[];
  onExpand?: (row: RowOut) => void;
  /** Moves the rows that can be ordered. */
  mover?: RowMover;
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

/** The full words of a cell, as its title where it may be cut. */
function cellWords(cell: CellOut): string | undefined {
  if (!cell.text) return undefined;
  return (
    cell.title ?? (cell.detail ? `${cell.text} · ${cell.detail}` : cell.text)
  );
}

/**
 * A row's title on the page, in the table and on the phone: its link, or its words where
 * it has no record to open. Focus goes to the nearest one when a row is taken away.
 */
export const ROW_TITLES =
  "[data-row-id] [data-row-title], li[data-row-id] > a[href]";

/** A row's controls, whose presses are their own. */
export const ROW_CONTROLS = "a, button, input, textarea";

/** The row's title, as the object in its controls' names and its writes' subject. */
export function rowTitle(row: RowOut): string {
  return row.cells?.title?.text ?? "";
}

/** One line that cuts with an ellipsis. */
const LINE = "block min-w-0 truncate";

function Detail({ cell }: { cell: CellOut }) {
  return cell.detail ? (
    <span className="text-muted-foreground">
      {W["record.detail"]}
      {cell.detail}
    </span>
  ) : null;
}

/**
 * A cell's words and its detail. In a table one line that cuts at its end; in a record
 * after the cell's avatar, with linked words that open their record: wrapping in a field,
 * and one line that cuts in a fact.
 */
function Words({
  cell,
  frame,
  className,
}: {
  cell: CellOut;
  frame: CellFrame;
  className?: string;
}) {
  if (frame === "table") {
    return (
      <span title={cellWords(cell)} className={cn(LINE, className)}>
        {cell.text}
        <Detail cell={cell} />
      </span>
    );
  }
  return (
    <span className="flex min-w-0 max-w-full items-baseline gap-x-1.5 break-words">
      {cell.avatar && (
        <span className="shrink-0 self-center">
          <PersonAvatar size="xs" avatar={cell.avatar} />
        </span>
      )}
      <span
        title={frame === "fact" ? cellWords(cell) : (cell.title ?? undefined)}
        className={frame === "fact" ? LINE : "min-w-0"}
      >
        {cell.link ? (
          <RecordLinkText link={cell.link} className={className}>
            {cell.text}
          </RecordLinkText>
        ) : (
          <span className={className}>{cell.text}</span>
        )}
        <Detail cell={cell} />
      </span>
    </span>
  );
}

/** A bar and its figures, as a row's progress, a group's, or a field's at a set width. */
export function Progress({
  progress,
  frame = "table",
}: {
  progress: ProgressOut;
  frame?: CellFrame;
}) {
  return (
    <span className="flex min-w-0 items-center gap-2">
      <span
        aria-hidden
        className={frame === "table" ? "min-w-0 flex-1" : "w-29"}
      >
        <ProgressBar size="sm" pct={progress.percent} />
      </span>
      <span className="shrink-0 text-xs tabular-nums text-muted-foreground">
        {progress.words}
      </span>
    </span>
  );
}

/** A decision's diamond, filled once decided. */
export function Diamond({ done, size }: { done: boolean; size: "sm" | "md" }) {
  return (
    <>
      <span
        aria-hidden
        className={cn(
          "shrink-0 rotate-45 rounded-xs border-[1.5px]",
          size === "md" ? "size-3.5" : "size-[11px]",
          done ? "border-primary bg-primary" : "border-warning",
        )}
      />
      <span className="sr-only">{W["table.decision"]}</span>
    </>
  );
}

/** A task row's done circle, with its toggle as sent, run by the list around it. */
export function RowDoneCircle({
  row,
  size,
  hit,
}: {
  row: RowOut;
  size: 18 | 24;
  hit?: "slot" | "touch";
}) {
  const actions = useCellActions();
  const toggle = row.toggle;
  return (
    <DoneCircle
      size={size}
      hit={hit}
      done={!!row.done}
      title={rowTitle(row)}
      pending={!!toggle && !!actions?.busy(row, toggle)}
      toggle={
        toggle && actions
          ? { label: toggle.label, run: () => actions.onAction(row, toggle) }
          : undefined
      }
    />
  );
}

/** The chevron that shows or hides a project's steps. */
function StepsChevron({ row }: { row: RowOut }) {
  const actions = useCellActions();
  const expanded = !!actions?.expanded?.includes(row.id);
  return (
    <button
      type="button"
      aria-label={W["row.steps_name"](rowTitle(row))}
      aria-expanded={expanded}
      onClick={() => actions?.onExpand?.(row)}
      className={cn(
        "flex size-6 items-center justify-center rounded-md hover:bg-muted",
        INSET_FOCUS,
      )}
    >
      <ExpandChevron expanded={expanded} />
    </button>
  );
}

/**
 * A row's mark: a task's done circle; a decision's diamond; the chevron of a project
 * with steps; else nothing.
 */
function LeadMark({ row }: { row: RowOut }) {
  if (row.has_children) return <StepsChevron row={row} />;
  if (row.type === "task") return <RowDoneCircle row={row} size={18} />;
  if (row.type === "decision") {
    return (
      <span className="flex size-6 items-center justify-center">
        <Diamond done={!!row.done} size="sm" />
      </span>
    );
  }
  return null;
}

function Title({ cell, row }: { cell: CellOut; row: RowOut }) {
  const actions = useCellActions();
  const words = cellWords(cell);
  const look = cn(
    LINE,
    row.done
      ? "font-normal text-muted-foreground"
      : row.type === "project"
        ? "font-bold text-foreground"
        : "font-medium text-foreground",
  );
  const link = row.link;
  const open = (e: MouseEvent) => {
    if (!link || !isPlainClick(e)) return;
    e.preventDefault();
    actions?.onOpen?.(link);
  };
  const href = link && actions?.hrefOf?.(link);
  return (
    <span className="flex min-w-0 items-center gap-2">
      {cell.avatar && <PersonAvatar size="xs" avatar={cell.avatar} />}
      {href ? (
        <a
          data-row-title
          href={href}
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
        // Focus comes here by script, when a row's action takes the row before it away.
        <span data-row-title tabIndex={-1} title={words} className={look}>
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
        <BusyButton
          key={action.key}
          busy={!!actions?.busy(row, action)}
          variant="secondary"
          aria-label={W["row.action_name"](action.label, rowTitle(row))}
          onClick={() => actions?.onAction(row, action)}
          className="focus-visible:ring-offset-0"
        >
          {action.label}
        </BusyButton>
      ))}
    </span>
  );
}

/**
 * A person or firm. In a table their avatar, or an empty one for no one, then the
 * words; in a field the words with the avatar the cell has.
 */
function Who({ cell, frame }: { cell: CellOut; frame: CellFrame }) {
  const tone = cell.tone ? TONE_TEXT[cell.tone] : "text-foreground";
  if (frame !== "table")
    return <Words cell={cell} frame={frame} className={tone} />;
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
      <Words cell={cell} frame={frame} className={tone} />
    </span>
  );
}

type Renderer = (
  cell: CellOut,
  row: RowOut | null,
  frame: CellFrame,
  align: ColumnOut["align"],
) => ReactNode;

/** The one map from a cell to its markup, for every frame. A field has no row. */
const CELL_RENDERERS: Record<CellKind, Renderer> = {
  check: (_cell, row) => row && <LeadMark row={row} />,
  title: (cell, row) => row && <Title cell={cell} row={row} />,
  status: (cell) =>
    cell.text ? (
      <ToneBadge tone={cell.tone ?? "muted"}>{cell.text}</ToneBadge>
    ) : null,
  who: (cell, _row, frame) => <Who cell={cell} frame={frame} />,
  // Figures line up in a table's column; a field's are proportional, as its words are.
  date: (cell, _row, frame) => (
    <Words
      cell={cell}
      frame={frame}
      className={cn(
        frame === "table" && "tabular-nums",
        cell.tone === "destructive"
          ? "font-semibold text-destructive-muted-foreground"
          : cell.tone === "warning"
            ? TONE_TEXT.warning
            : "text-foreground",
      )}
    />
  ),
  // Untoned words are muted in a table and take the field's color in a field.
  text: (cell, _row, frame) => (
    <Words
      cell={cell}
      frame={frame}
      className={cn(
        cell.tone ? TONE_TEXT[cell.tone] : frame === "table" && TONE_TEXT.muted,
      )}
    />
  ),
  progress: (cell, _row, frame) =>
    cell.progress ? <Progress progress={cell.progress} frame={frame} /> : null,
  count: (cell, _row, frame, align) => (
    <Words
      cell={cell}
      frame={frame}
      className={cn(
        frame === "table" && "tabular-nums",
        align === "end" && "text-right",
      )}
    />
  ),
  actions: (cell, row, frame) =>
    row && <Actions cell={cell} row={row} frame={frame} />,
};

/** Whether a cell has anything to show. */
function hasValue(cell: CellOut | undefined, kind: CellKind): boolean {
  if (kind === "check") return true;
  return !!(
    cell &&
    (cell.text || cell.progress || cell.actions?.length || cell.avatar)
  );
}

/**
 * A cell's markup by its kind: a table row's by its column, a record's field by the
 * field's kind. A cell with no value is nothing in a table and a muted dash in a field.
 * A cell with a picker is edited in it, as the `record` it is of: a row's is the row's.
 */
export function renderCell(
  cell: CellOut | undefined,
  row: RowOut | null,
  frame: CellFrame,
  column: Pick<ColumnOut, "kind" | "label"> & Partial<Pick<ColumnOut, "align">>,
  record: RecordRef | null = row && { id: row.id, title: rowTitle(row) },
): ReactNode {
  const { kind, label } = column;
  const shown = hasValue(cell, kind) ? (
    CELL_RENDERERS[kind](cell ?? {}, row, frame, column.align ?? "start")
  ) : frame === "table" ? null : (
    <span className="text-muted-foreground">{W["record.empty_value"]}</span>
  );
  if (!cell?.picker || !record) return shown;
  return (
    <Editor
      record={record}
      cell={cell}
      picker={cell.picker}
      label={label}
      frame={frame}
      words={cellWords(cell)}
    >
      {shown}
    </Editor>
  );
}
