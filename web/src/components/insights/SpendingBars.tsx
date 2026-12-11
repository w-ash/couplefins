import { Link } from "react-router";
import { cn } from "@/lib/cn";
import { formatCurrency, formatPercent } from "@/lib/format";
import type { DrillTo, SliceDatum } from "@/lib/spending-flow";
import { buildTransactionsUrl } from "@/lib/transaction-links";

const rowClass =
  "block rounded-md px-1.5 py-1 transition-colors hover:bg-muted/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";

/** Proportional horizontal bars, biggest first — the most readable form for
 * a dozen rows. Each row links to its transactions; a drillable row drills. */
export function SpendingBars({
  slices,
  drill,
}: {
  slices: SliceDatum[];
  drill: DrillTo;
}) {
  // "Everything else" comes last but can outweigh the largest single slice.
  const max = Math.max(0, ...slices.map((s) => s.amount));
  return (
    <ul className="space-y-2" data-testid="spending-bars">
      {slices.map((slice) => {
        const width = max > 0 ? `${(slice.amount / max) * 100}%` : "0%";
        const body = (
          <>
            <div className="flex items-baseline justify-between gap-3 text-sm">
              <span className="truncate text-foreground">{slice.name}</span>
              <span className="shrink-0 tabular-nums text-foreground">
                {formatCurrency(slice.amount)}
                <span className="ml-1.5 text-xs text-muted-foreground">
                  {formatPercent(slice.share * 100, 0)}
                </span>
              </span>
            </div>
            <div className="mt-1 h-2 rounded-full bg-muted">
              <div
                className="h-2 rounded-full transition-[width] duration-300 ease-out"
                style={{ width, background: slice.color }}
              />
            </div>
          </>
        );
        const open = drill(slice);
        return (
          <li key={slice.id}>
            {open ? (
              <button
                type="button"
                className={cn("w-full text-left", rowClass)}
                onClick={open}
              >
                {body}
              </button>
            ) : (
              <Link to={buildTransactionsUrl(slice.link)} className={rowClass}>
                {body}
              </Link>
            )}
          </li>
        );
      })}
    </ul>
  );
}
