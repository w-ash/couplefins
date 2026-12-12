import { Lock } from "lucide-react";
import { type ReactNode, useMemo } from "react";
import { Link } from "react-router";
import type {
  MonthHistoryEntryResponse,
  PersonalMonthHistoryEntryResponse,
} from "@/api/generated/model";
import { useGetSettleUpData } from "@/api/generated/settlements/settlements";
import { Section } from "@/components/Section";
import { MonthBalance, MonthStatus } from "@/components/settle/MonthState";
import type { People } from "@/components/settle/people";
import { ToneBadge } from "@/components/ToneBadge";
import { cn } from "@/lib/cn";
import {
  currentMonth,
  currentYear,
  formatCurrency,
  MONTHS,
} from "@/lib/format";
import {
  amountCellClass,
  amountHeaderCellClass,
  cellClass,
  headerCellClass,
  tableHeaderRowClass,
  wideOnlyClass,
} from "@/lib/layout";
import { findMonth, ledgerMonthKey, newestPaymentByMonth } from "@/lib/ledger";
import { buildTransactionsUrl } from "@/lib/transaction-links";

interface Column<T> {
  header: string;
  amount?: boolean;
  /** Shown from `sm` up only. */
  wide?: boolean;
  cell: (entry: T) => ReactNode;
}

type Entry = { year: number; month: number; is_finalized?: boolean };

function columnClass(
  column: { amount?: boolean; wide?: boolean },
  header: boolean,
): string {
  const base = column.amount
    ? header
      ? amountHeaderCellClass
      : amountCellClass
    : header
      ? headerCellClass
      : cellClass;
  return cn(base, column.wide && wideOnlyClass);
}

/** One row per month, its name a link to that month's transactions. */
function MonthHistory<T extends Entry>({
  description,
  entries,
  columns,
  scope,
}: {
  description: string;
  entries: T[];
  columns: Column<T>[];
  scope?: "personal";
}) {
  if (entries.length === 0) return null;
  return (
    <Section title="Month History" description={description}>
      <table className="w-full text-sm">
        <thead>
          <tr className={tableHeaderRowClass}>
            <th scope="col" className={headerCellClass}>
              Month
            </th>
            {columns.map((column) => (
              <th
                key={column.header}
                scope="col"
                className={columnClass(column, true)}
              >
                {column.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {entries.map((entry) => (
            <tr
              key={`${entry.year}-${entry.month}`}
              className="border-b border-border-muted"
            >
              <th
                scope="row"
                className={cn(cellClass, "text-left font-normal")}
              >
                <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
                  <Link
                    to={buildTransactionsUrl({
                      range: { year: entry.year, month: entry.month },
                      scope,
                    })}
                    className="font-medium text-foreground hover:text-primary hover:underline"
                  >
                    {MONTHS[entry.month - 1]} {entry.year}
                  </Link>
                  {entry.is_finalized && (
                    <ToneBadge tone="primary" icon={Lock}>
                      Locked
                    </ToneBadge>
                  )}
                </span>
              </th>
              {columns.map((column) => (
                <td key={column.header} className={columnClass(column, false)}>
                  {column.cell(entry)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </Section>
  );
}

/**
 * The household months: each month's balance and state as Settle Up words them, then
 * spending (both people's when `all`).
 */
export function HouseholdMonthHistory({
  entries,
  people,
  all,
}: {
  entries: MonthHistoryEntryResponse[];
  people: People;
  all: boolean;
}) {
  // Settle Up's own query, so a month reads the same on both pages.
  const ledger = useGetSettleUpData(
    { year: currentYear(), month: currentMonth() },
    { query: { refetchInterval: 5_000 } },
  ).data;
  const paidOn = useMemo(
    () => newestPaymentByMonth(ledger?.settlements ?? []),
    [ledger],
  );
  return (
    <MonthHistory
      description="Track spending and settlement status across months"
      entries={entries}
      columns={[
        {
          header: "Settlement",
          cell: (entry) => {
            if (!ledger) return null;
            const month = findMonth(ledger.months, entry.year, entry.month);
            return (
              <span className="flex flex-wrap items-center gap-x-2 gap-y-1 text-muted-foreground">
                {month ? (
                  <>
                    <span>
                      <MonthBalance month={month} people={people} />
                    </span>
                    <MonthStatus
                      month={month}
                      paidOn={paidOn.get(ledgerMonthKey(month)) ?? null}
                    />
                  </>
                ) : (
                  "No balance"
                )}
              </span>
            );
          },
        },
        {
          header: all ? "Total Spending" : "Spending",
          amount: true,
          cell: (entry) =>
            formatCurrency(
              (all ? entry.total_all_spending : null) ??
                entry.total_household_spending,
            ),
        },
      ]}
    />
  );
}

/** My months: my spending, then its household and personal parts. */
export function PersonalMonthHistory({
  entries,
}: {
  entries: PersonalMonthHistoryEntryResponse[];
}) {
  return (
    <MonthHistory
      description="Your spending across months"
      entries={entries}
      scope="personal"
      columns={[
        {
          header: "My Spending",
          amount: true,
          cell: (entry) => formatCurrency(entry.total_spending),
        },
        {
          header: "Breakdown",
          amount: true,
          wide: true,
          cell: (entry) => (
            <span className="text-muted-foreground">
              {formatCurrency(entry.household_portion)} household
              {entry.own_spending > 0 &&
                ` / ${formatCurrency(entry.own_spending)} personal`}
            </span>
          ),
        },
      ]}
    />
  );
}
