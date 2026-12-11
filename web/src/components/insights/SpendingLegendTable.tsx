import { ChevronRight } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { ExpandChevron } from "@/components/ExpandChevron";
import { cn } from "@/lib/cn";
import { formatCurrency, formatPercent } from "@/lib/format";
import { textLinkClass } from "@/lib/input-styles";
import {
  amountCellClass,
  amountHeaderCellClass,
  cellClass,
  headerCellClass,
  tableHeaderRowClass,
} from "@/lib/layout";
import type { DrillTo, SliceDatum } from "@/lib/spending-flow";
import { buildTransactionsUrl } from "@/lib/transaction-links";

const rowButtonClass =
  "flex w-full items-center justify-between gap-2 text-left text-foreground hover:text-primary";

/**
 * The legend as a table: swatch, name, amount, share. A row that can drill
 * opens its breakdown; every other row is a link to its transactions. This
 * is also the keyboard path for what the charts do on click.
 */
export function SpendingLegendTable({
  slices,
  drill,
}: {
  slices: SliceDatum[];
  drill: DrillTo;
}) {
  const [expandedOther, setExpandedOther] = useState(false);
  return (
    <table className="w-full text-sm" data-testid="spending-legend">
      <thead>
        <tr className={cn(tableHeaderRowClass, "text-xs")}>
          <th scope="col" className={headerCellClass}>
            Name
          </th>
          <th scope="col" className={amountHeaderCellClass}>
            Amount
          </th>
          <th scope="col" className={amountHeaderCellClass}>
            Share
          </th>
        </tr>
      </thead>
      <tbody>
        {slices.map((slice) => {
          const open = drill(slice);
          const label = (
            <span className="flex items-center gap-2">
              <span
                aria-hidden
                className="inline-block size-2.5 shrink-0 rounded-sm"
                style={{ background: slice.color }}
              />
              <span className="truncate">{slice.name}</span>
            </span>
          );
          return (
            <tr
              key={slice.id}
              className="border-b border-border-muted transition-colors hover:bg-muted/50"
            >
              <td className={cn(cellClass, "w-full")}>
                {open ? (
                  <button
                    type="button"
                    onClick={open}
                    className={rowButtonClass}
                  >
                    {label}
                    <ChevronRight className="size-3.5 shrink-0 text-muted-foreground" />
                  </button>
                ) : slice.members ? (
                  <>
                    <button
                      type="button"
                      aria-expanded={expandedOther}
                      onClick={() => setExpandedOther((v) => !v)}
                      className={rowButtonClass}
                    >
                      {label}
                      <ExpandChevron expanded={expandedOther} />
                    </button>
                    {expandedOther && (
                      <p className="mt-1 pl-4.5 text-xs text-muted-foreground">
                        {slice.members.join(", ")} ·{" "}
                        <Link
                          to={buildTransactionsUrl(slice.link)}
                          className={textLinkClass}
                        >
                          View transactions
                        </Link>
                      </p>
                    )}
                  </>
                ) : (
                  <Link
                    to={buildTransactionsUrl(slice.link)}
                    className="flex items-center text-foreground hover:text-primary"
                  >
                    {label}
                  </Link>
                )}
              </td>
              <td className={cn(amountCellClass, "text-foreground")}>
                {formatCurrency(slice.amount)}
              </td>
              <td className={cn(amountCellClass, "text-muted-foreground")}>
                {formatPercent(slice.share * 100, 0)}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
