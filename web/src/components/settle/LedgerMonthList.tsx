import { CheckCircle2, Circle, Clock, type LucideIcon } from "lucide-react";
import { type ReactNode, useMemo } from "react";
import type {
  LedgerMonthResponse,
  LedgerSettlementResponse,
} from "@/api/generated/model";
import { ExpandChevron } from "@/components/ExpandChevron";
import { Section } from "@/components/Section";
import { type People, Person } from "@/components/settle/people";
import { ToneBadge } from "@/components/ToneBadge";
import { cn } from "@/lib/cn";
import { formatCurrency, formatMonthYear, formatShortDate } from "@/lib/format";
import {
  ledgerMonthKey,
  type MonthPaidState,
  monthPaidState,
} from "@/lib/ledger";
import type { Tone } from "@/lib/tone";

const STATUS_CHIP: Record<
  MonthPaidState,
  { icon: LucideIcon; tone: Tone; label: string; dated: boolean }
> = {
  settled: {
    icon: CheckCircle2,
    tone: "primary",
    label: "settled",
    dated: true,
  },
  paid: { icon: CheckCircle2, tone: "muted", label: "paid", dated: true },
  partial: {
    icon: Clock,
    tone: "warning",
    label: "partially settled",
    dated: false,
  },
  unpaid: { icon: Circle, tone: "muted", label: "unpaid", dated: false },
};

function StatusChip({
  month,
  paidOn,
}: {
  month: LedgerMonthResponse;
  // When the newest covering payment landed.
  paidOn: string | null;
}) {
  const { icon, tone, label, dated } = STATUS_CHIP[monthPaidState(month)];
  return (
    <ToneBadge tone={tone} icon={icon}>
      {dated && paidOn ? `${label} ${formatShortDate(paidOn)}` : label}
    </ToneBadge>
  );
}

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
  // Newest covering payment per month, keyed by ledgerMonthKey — built once,
  // since settlement history grows without bound.
  const coveredDates = useMemo(() => {
    const newest = new Map<string, string>();
    for (const s of settlements) {
      for (const p of s.portions ?? []) {
        const key = ledgerMonthKey(p);
        const prev = newest.get(key);
        if (prev === undefined || s.settled_at > prev) {
          newest.set(key, s.settled_at);
        }
      }
    }
    return newest;
  }, [settlements]);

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
          const balance = m.balance;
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
                  {balance ? (
                    <>
                      {/* The hero already names the year's direction — a row
                          names its person only when it runs the other way. */}
                      {m.runs_against_year && (
                        <>
                          <Person people={people} id={balance.from_person_id} />{" "}
                          owes{" "}
                        </>
                      )}
                      <span className="tabular-nums text-foreground">
                        {formatCurrency(balance.amount)}
                      </span>
                    </>
                  ) : (
                    "No balance"
                  )}
                </span>
                <span className="ml-auto">
                  <StatusChip
                    month={m}
                    paidOn={coveredDates.get(key) ?? null}
                  />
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
