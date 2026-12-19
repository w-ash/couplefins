import { Plus } from "lucide-react";
import { type MouseEvent, memo } from "react";
import type { ColumnOut, GroupOut, RowOut } from "@/api/generated/model";
import { cn } from "@/lib/cn";
import { INSET_FOCUS, renderCell, useCellActions } from "./cells";
import type { Density } from "./useTableLayout";
import { isLead, isTitle } from "./useTableLayout";

/** A body cell: one line, cut with an ellipsis, over a quiet rule. */
const CELL =
  "overflow-hidden border-b border-border-muted align-middle text-sm whitespace-nowrap text-ellipsis";

/** Row heights; the Add button fills its row above the row's 1 px rule. */
const HEIGHT: Record<Density, { row: string; add: string; addButton: string }> =
  {
    compact: { row: "h-9", add: "h-8", addButton: "h-[31px]" },
    comfortable: { row: "h-11", add: "h-9", addButton: "h-[35px]" },
  };

/** Every cell's fill, by the row's state; an open row keeps its fill under the pointer. */
function rowLook(row: RowOut, open: boolean): string {
  if (open) return "[&>*]:bg-accent";
  return cn(
    "hover:[&>*]:bg-muted/50 focus-within:[&>*]:bg-muted/50",
    row.type === "project" && "[&>*]:bg-card",
  );
}

/** A row's controls, whose presses are their own. */
const CONTROLS = "a, button, input, [role=separator]";

/**
 * One record's row. A press anywhere but on its controls opens the row's record, as
 * its title does; a row with no link opens nothing.
 */
export const TableRow = memo(function TableRow({
  row,
  columns,
  open,
  density,
}: {
  row: RowOut;
  columns: ColumnOut[];
  open: boolean;
  density: Density;
}) {
  const actions = useCellActions();
  const link = row.link;
  const onClick = (e: MouseEvent<HTMLTableRowElement>) => {
    if (!link || e.button !== 0) return;
    if ((e.target as Element).closest(CONTROLS)) return;
    if (window.getSelection()?.toString()) return;
    actions?.onOpen?.(link);
  };
  const height = HEIGHT[density].row;
  return (
    <tr
      data-row-id={row.id}
      aria-current={open ? "true" : undefined}
      onClick={onClick}
      className={cn(
        "[&>*]:transition-colors [&>*]:duration-150",
        rowLook(row, open),
        link && "cursor-pointer",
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
        return (
          <td
            key={column.key}
            className={cn(
              CELL,
              height,
              isLead(column) ? "px-1.5" : "px-2",
              column.align === "end" && "text-right",
              bar,
            )}
          >
            {renderCell(row.cells?.[column.key], row, "table", column)}
          </td>
        );
      })}
    </tr>
  );
});

/**
 * A group's Add row: its words, at the title's left edge, open the page's way to add
 * one to the group. A table with a lead column shows the Plus in it.
 */
export function AddRow({
  group,
  columns,
  density,
  onAdd,
}: {
  group: GroupOut;
  columns: ColumnOut[];
  density: Density;
  onAdd: (group: GroupOut) => void;
}) {
  const lead = columns.some(isLead);
  const height = HEIGHT[density].add;
  return (
    <tr className="hover:[&>*]:bg-muted/50">
      {lead && (
        <td className={cn(CELL, height, "px-1.5")}>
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
