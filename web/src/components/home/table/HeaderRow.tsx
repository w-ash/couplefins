import { ArrowDown, ArrowUp } from "lucide-react";
import {
  type KeyboardEvent,
  type PointerEvent,
  useEffect,
  useRef,
  useState,
} from "react";
import type { ColumnOut, Direction } from "@/api/generated/model";
import { cn } from "@/lib/cn";
import { W } from "@/lib/home-words";
import { INSET_FOCUS } from "@/lib/input-styles";
import { OVER_GRIPS } from "./GroupHeader";
import { clampWidth, isLead, isTitle, MAX_WIDTH } from "./useTableLayout";

const HEAD =
  "sticky top-0 h-8 bg-background border-b border-border text-left align-middle text-xs font-medium text-muted-foreground whitespace-nowrap";

/** One key press's change of a width: 8 px, 32 with Shift. */
const STEP = 8;
const BIG_STEP = 32;

/**
 * The handle on a column's right edge: a drag sets its width live and saves it on
 * release (Escape puts it back); a double-click restores the server's width; the
 * arrows, Home and End change it from the keyboard.
 */
function ResizeHandle({
  column,
  width,
  onDraft,
  onCommit,
  last,
}: {
  column: ColumnOut;
  width: number;
  /** The table's last column, whose handle stays inside the table. */
  last: boolean;
  /** A width while dragging, or null when the drag ends. */
  onDraft: (width: number | null) => void;
  /** A width to keep, or null for the server's. */
  onCommit: (width: number | null) => void;
}) {
  const drag = useRef<{ x: number; width: number; now: number } | null>(null);
  const [dragging, setDragging] = useState(false);

  useEffect(() => {
    if (!dragging) return;
    const onKeyDown = (e: globalThis.KeyboardEvent) => {
      if (e.key !== "Escape") return;
      e.preventDefault();
      e.stopPropagation();
      drag.current = null;
      setDragging(false);
      onDraft(null);
    };
    document.addEventListener("keydown", onKeyDown, true);
    return () => document.removeEventListener("keydown", onKeyDown, true);
  }, [dragging, onDraft]);

  const onPointerDown = (e: PointerEvent<HTMLDivElement>) => {
    if (e.button !== 0) return;
    e.preventDefault();
    e.currentTarget.setPointerCapture?.(e.pointerId);
    drag.current = { x: e.clientX, width, now: width };
    setDragging(true);
  };
  const onPointerMove = (e: PointerEvent<HTMLDivElement>) => {
    const d = drag.current;
    if (!d) return;
    d.now = clampWidth(column, d.width + e.clientX - d.x);
    onDraft(d.now);
  };
  const onPointerUp = () => {
    const d = drag.current;
    drag.current = null;
    setDragging(false);
    onDraft(null);
    if (d && d.now !== d.width) onCommit(d.now);
  };
  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    const step = e.shiftKey ? BIG_STEP : STEP;
    const next =
      e.key === "ArrowLeft"
        ? width - step
        : e.key === "ArrowRight"
          ? width + step
          : e.key === "Home"
            ? column.min_width
            : e.key === "End"
              ? MAX_WIDTH
              : null;
    if (next === null) return;
    e.preventDefault();
    onCommit(clampWidth(column, next));
  };

  return (
    // biome-ignore lint/a11y/useSemanticElements: a focusable separator is the ARIA pattern for a splitter; <hr> takes no focus.
    <div
      role="separator"
      aria-orientation="vertical"
      aria-label={W["table.resize_name"](column.label)}
      aria-valuenow={width}
      aria-valuemin={column.min_width}
      aria-valuemax={MAX_WIDTH}
      aria-valuetext={W["table.resize_value"](width)}
      tabIndex={0}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerUp}
      onPointerCancel={onPointerUp}
      onDoubleClick={() => onCommit(null)}
      onKeyDown={onKeyDown}
      className={cn(
        last ? "right-0" : "-right-1",
        "group/handle absolute top-0 flex h-full w-2 cursor-col-resize touch-none justify-center focus-visible:outline-2 focus-visible:outline-ring",
        INSET_FOCUS,
      )}
    >
      <span
        aria-hidden
        className={cn(
          "h-full w-0.5",
          dragging
            ? "bg-primary"
            : "group-hover/handle:bg-border group-focus-visible/handle:bg-primary",
        )}
      />
    </div>
  );
}

/**
 * The table's column header: each label, a sort button where the column is a sort key,
 * and a resize handle on every column but the lead and the title.
 */
export function HeaderRow({
  columns,
  widthOf,
  sort,
  direction,
  onSort,
  onDraft,
  onCommit,
}: {
  columns: ColumnOut[];
  widthOf: (column: ColumnOut) => number;
  /** The read's sort key. */
  sort: string;
  direction: Direction | undefined;
  onSort: (key: string) => void;
  onDraft: (column: ColumnOut, width: number | null) => void;
  onCommit: (column: ColumnOut, width: number | null) => void;
}) {
  return (
    <tr>
      {columns.map((column, i) => {
        // Each cell sits above the next, so a handle that straddles an edge is reachable.
        const layer = { zIndex: Math.max(11, 29 - i) };
        if (isLead(column)) {
          return (
            <th
              key={column.key}
              scope="col"
              style={layer}
              className={cn(HEAD, OVER_GRIPS, "px-1.5")}
            >
              <span className="sr-only">{W["table.lead_done"]}</span>
            </th>
          );
        }
        const active = column.sortable && column.key === sort;
        const Arrow = direction === "descending" ? ArrowDown : ArrowUp;
        const label = (
          <span className="block truncate" title={column.label}>
            {column.label}
          </span>
        );
        return (
          <th
            key={column.key}
            scope="col"
            aria-sort={active ? direction : undefined}
            style={layer}
            className={cn(HEAD, "px-2", column.align === "end" && "text-right")}
          >
            {column.sortable ? (
              <button
                type="button"
                onClick={() => onSort(column.key)}
                className={cn(
                  "-mx-2 flex h-full w-[calc(100%+16px)] min-w-0 items-center gap-1 px-2 hover:text-foreground",
                  column.align === "end" && "justify-end",
                  active && "text-foreground",
                  INSET_FOCUS,
                )}
              >
                {label}
                {active && (
                  <Arrow
                    aria-hidden
                    className="size-3.5 shrink-0 text-foreground"
                  />
                )}
              </button>
            ) : (
              label
            )}
            {!isTitle(column) && (
              <ResizeHandle
                column={column}
                width={widthOf(column)}
                last={i === columns.length - 1}
                onDraft={(w) => onDraft(column, w)}
                onCommit={(w) => onCommit(column, w)}
              />
            )}
          </th>
        );
      })}
    </tr>
  );
}
