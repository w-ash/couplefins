import { type ReactNode, useMemo } from "react";
import type {
  LedgerMonthResponse,
  LedgerSettlementResponse,
} from "@/api/generated/model";
import { ExpandChevron } from "@/components/ExpandChevron";
import { Section } from "@/components/Section";
import { MonthBalance, MonthStatus } from "@/components/settle/MonthState";
import type { People } from "@/components/settle/people";
import { cn } from "@/lib/cn";
import { formatMonthYear } from "@/lib/format";
import { ledgerMonthKey, newestPaymentByMonth } from "@/lib/ledger";

export function LedgerMonthList({
  months,
  year,
  settlements,
  expandedKey,
  onToggle,
  people,
  renderExpanded,
  emptyLabel,
}: {
  // Scoped to `year` by the caller; rendered oldest first regardless of
  // the order they arrive in.
  months: LedgerMonthResponse[];
  year: number;
  settlements: LedgerSettlementResponse[];
  expandedKey: string | null;
  onToggle: (month: LedgerMonthResponse) => void;
  people: People;
  // Month-scoped drill-down content — supplied by the page, which owns the
  // month-scoped data fetch.
  renderExpanded: (month: LedgerMonthResponse) => ReactNode;
  // Shown in place of the list when the year holds no rows. Omit to render
  // nothing at all.
  emptyLabel?: string;
}) {
  // Built once, since settlement history grows without bound.
  const paidOn = useMemo(
    () => newestPaymentByMonth(settlements),
    [settlements],
  );

  if (months.length === 0 && emptyLabel === undefined) return null;

  const oldestFirst = [...months].sort((a, b) => a.month - b.month);

  return (
    <Section
      title="Months"
      description={`Each ${year} month's balance after its payments`}
    >
      {months.length === 0 && (
        <p className="text-sm text-muted-foreground">{emptyLabel}</p>
      )}
      <div className="divide-y divide-border-muted">
        {oldestFirst.map((m) => {
          const key = ledgerMonthKey(m);
          const isExpanded = expandedKey === key;
          return (
            <div key={key}>
              <button
                type="button"
                onClick={() => onToggle(m)}
                aria-expanded={isExpanded}
                className={cn(
                  "flex min-h-11 w-full flex-wrap items-center gap-x-3 gap-y-1 px-1 py-3 text-left transition-colors",
                  "hover:bg-muted/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                )}
              >
                <ExpandChevron expanded={isExpanded} />
                <span className="min-w-28 font-medium text-foreground">
                  {formatMonthYear(m.year, m.month, "long")}
                </span>
                <span className="text-sm text-muted-foreground">
                  <MonthBalance month={m} people={people} />
                </span>
                <span className="ml-auto">
                  <MonthStatus month={m} paidOn={paidOn.get(key) ?? null} />
                </span>
              </button>
              {isExpanded && (
                <div className="space-y-4 pt-1 pb-4 sm:pl-7">
                  {renderExpanded(m)}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </Section>
  );
}
