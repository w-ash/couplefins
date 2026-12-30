import type { ReactNode } from "react";
import { cn } from "@/lib/cn";
import { formatCurrency } from "@/lib/format";
import { forOwner, type Owner } from "@/lib/house";
import {
  amountCellClass,
  amountHeaderCellClass,
  cellClass,
  headerCellClass,
  tableHeaderRowClass,
} from "@/lib/layout";

export interface AmountColumn<T> {
  label: string;
  value: (entry: T) => number;
  className?: string;
}

/** One row of amounts for each owner; `note` goes under the owner's name. */
export function OwnerAmountsTable<T extends { person_id: string }>({
  columns,
  entries,
  owners,
  note,
  labelledBy,
}: {
  columns: AmountColumn<T>[];
  entries: T[];
  owners: Owner[];
  note?: (entry: T) => ReactNode;
  labelledBy?: string;
}) {
  return (
    <div className="overflow-x-auto">
      <table aria-labelledby={labelledBy} className="w-full text-sm">
        <thead>
          <tr className={tableHeaderRowClass}>
            <th scope="col" className={headerCellClass}>
              Owner
            </th>
            {columns.map((c) => (
              <th
                key={c.label}
                scope="col"
                className={cn(amountHeaderCellClass, c.className)}
              >
                {c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {owners.map((o) => {
            const entry = forOwner(entries, o.id);
            return (
              entry && (
                <tr key={o.id} className="border-b border-border-muted">
                  <td className={cellClass}>
                    {o.name}
                    {note?.(entry)}
                  </td>
                  {columns.map((c) => (
                    <td
                      key={c.label}
                      className={cn(amountCellClass, c.className)}
                    >
                      {formatCurrency(c.value(entry))}
                    </td>
                  ))}
                </tr>
              )
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
