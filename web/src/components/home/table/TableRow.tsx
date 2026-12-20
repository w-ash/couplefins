import { Plus } from "lucide-react";
import { type MouseEvent, memo } from "react";
import type { ColumnOut, GroupOut, RowOut } from "@/api/generated/model";
import { cn } from "@/lib/cn";
import { INSET_FOCUS } from "@/lib/input-styles";
import { ROW_CONTROLS, renderCell, useCellActions } from "./cells";
import { Grip, GripOff } from "./MoveMenu";
import type { Density } from "./useTableLayout";
import { isLead, isTitle } from "./useTableLayout";

/** A body cell: one line over a quiet rule. */
const LINE =
  "border-b border-border-muted align-middle text-sm whitespace-nowrap";
/** A cell of words, cut with an ellipsis. */
const CELL = `overflow-hidden text-ellipsis ${LINE}`;

/** Row heights; the Add button fills its row above the row's 1 px rule. */
const HEIGHT: Record<Density, { row: string; add: string; addButton: string }> =
  {
    compact: { row: "h-9", add: "h-8", addButton: "h-[31px]" },
    comfortable: { row: "h-11", add: "h-9", addButton: "h-[35px]" },
  };

/** Every cell's fill, by the row's state; an open row, and one a drop would go in, keep theirs under the pointer. */
function rowLook(row: RowOut, filled: boolean): string {
  if (filled) return "[&>*]:bg-accent";
  return cn(
    "hover:[&>*]:bg-muted/50 focus-within:[&>*]:bg-muted/50",
    row.type === "project" && "[&>*]:bg-card",
  );
}

/** The lead cell's padding: a step under its project is marked one slot in. */
const leadPad = (under: string | undefined) =>
  under ? "pr-1.5 pl-7.5" : "px-1.5";

/** A row on its way: being dragged, or to another list. */
const DIMMED = "opacity-40";
/** A header or row a drop would go in, last. */
export const TAKING = "bg-accent outline-2 -outline-offset-2 outline-primary";

/**
 * One record's row. A press anywhere but on its controls opens the row's record, as
 * its title does; a row with no link opens nothing. A step shown under its project
 * names it in `under`. Its grip shows with `grip`, or with the words why it does not
 * drag now; it is `dimmed` while it moves, and `taking` while a drop would go in it.
 */
export const TableRow = memo(function TableRow({
  row,
  columns,
  open,
  density,
  under,
  grip = false,
  dimmed = false,
  taking = false,
}: {
  row: RowOut;
  columns: ColumnOut[];
  open: boolean;
  density: Density;
  under?: string;
  grip?: boolean | string;
  dimmed?: boolean;
  taking?: boolean;
}) {
  const actions = useCellActions();
  const link = row.link;
  const onClick = (e: MouseEvent<HTMLTableRowElement>) => {
    if (!link || e.button !== 0) return;
    const target = e.target as Element;
    // A press in a cell's layer comes here through React's tree alone.
    if (!e.currentTarget.contains(target)) return;
    if (target.closest(ROW_CONTROLS)) return;
    if (window.getSelection()?.toString()) return;
    actions?.onOpen?.(link);
  };
  const height = HEIGHT[density].row;
  return (
    <tr
      data-row-id={row.id}
      data-under={under}
      aria-current={open ? "true" : undefined}
      onClick={onClick}
      className={cn(
        // Its grip hangs out of it.
        "group/row relative [&>*]:transition-colors [&>*]:duration-150",
        rowLook(row, open || taking),
        link && "cursor-pointer",
        dimmed && DIMMED,
        taking && TAKING,
      )}
    >
      {columns.map((column, i) => {
        const bar = open && i === 0 && "shadow-[inset_2px_0_0_var(--primary)]";
        if (isTitle(column)) {
          return (
            <th
              key={column.key}
              scope="row"
              className={cn(CELL, height, "px-2 text-left font-normal", bar)}
            >
              {renderCell(row.cells?.[column.key], row, "table", column)}
            </th>
          );
        }
        const lead = isLead(column);
        return (
          <td
            key={column.key}
            className={cn(
              lead ? LINE : CELL,
              height,
              lead ? leadPad(under) : "px-2",
              column.align === "end" && "text-right",
              bar,
            )}
          >
            {lead &&
              (typeof grip === "string" ? (
                <GripOff row={row} why={grip} />
              ) : (
                grip && <Grip row={row} />
              ))}
            {renderCell(row.cells?.[column.key], row, "table", column)}
          </td>
        );
      })}
    </tr>
  );
});

/**
 * A group's Add row: its words, at the title's left edge, open the page's way to add
 * one to the group. A table with a lead column shows the Plus in it; under a project,
 * one slot in, dimmed with it.
 */
export function AddRow({
  group,
  columns,
  density,
  under,
  dimmed = false,
  onAdd,
}: {
  group: GroupOut;
  columns: ColumnOut[];
  density: Density;
  under?: string;
  dimmed?: boolean;
  onAdd: (group: GroupOut) => void;
}) {
  const lead = columns.some(isLead);
  const height = HEIGHT[density].add;
  return (
    <tr
      data-under={under}
      className={cn("hover:[&>*]:bg-muted/50", dimmed && DIMMED)}
    >
      {lead && (
        <td className={cn(CELL, height, leadPad(under))}>
          <span className="flex size-6 items-center justify-center">
            <Plus aria-hidden className="size-4 text-muted-foreground" />
          </span>
        </td>
      )}
      <td
        colSpan={columns.length - (lead ? 1 : 0)}
        className={cn(CELL, height, "p-0")}
      >
        <button
          type="button"
          onClick={() => onAdd(group)}
          className={cn(
            "flex w-full min-w-0 items-center px-2 text-left text-sm text-muted-foreground hover:text-foreground",
            HEIGHT[density].addButton,
            INSET_FOCUS,
          )}
        >
          <span className="truncate">{group.add_label}</span>
        </button>
      </td>
    </tr>
  );
}
