import { ArrowRight, CheckCircle2, Clock, Lock } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router";
import type {
  MonthHistoryEntryResponse,
  PersonalMonthHistoryEntryResponse,
} from "@/api/generated/model";
import { Section } from "@/components/Section";
import { ToneBadge } from "@/components/ToneBadge";
import { cn } from "@/lib/cn";
import { buildSettlementLabel, formatCurrency, MONTHS } from "@/lib/format";
import {
  amountCellClass,
  amountHeaderCellClass,
  cellClass,
  headerCellClass,
  tableHeaderRowClass,
  wideOnlyClass,
} from "@/lib/layout";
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

const iconClass = "mr-1.5 inline size-3 align-[-1px]";

/** A month's settlement: settled, part paid, or still owed. */
function SettlementCell({
  entry,
  personNames,
}: {
  entry: MonthHistoryEntryResponse;
  personNames: Map<string, string>;
}) {
  const status = entry.settlement_status;
  // settlement_amount is the month's gross before payments; the row shows
  // what is still unpaid, so a part-paid month does not overstate it.
  const label =
    status === "settled"
      ? "All settled"
      : buildSettlementLabel(
          entry.settlement_from_person_id
            ? {
                amount: entry.settlement_remaining,
                from_person_id: entry.settlement_from_person_id,
                to_person_id: entry.settlement_to_person_id ?? undefined,
              }
            : null,
          personNames,
          { settledLabel: "All settled", includeToName: true },
        );
  return (
    // Inline, not flex, so the sentence wraps as text in a narrow column.
    <span className="text-muted-foreground">
      {status === "settled" ? (
        <CheckCircle2 className={cn(iconClass, "text-positive")} />
      ) : status === "partially_settled" ? (
        <Clock className={cn(iconClass, "text-warning-muted-foreground")} />
      ) : (
        <ArrowRight className={cn(iconClass, "text-muted-foreground/70")} />
      )}
      {label}
      {status === "partially_settled" && (
        <span className="ml-1 text-xs text-warning-muted-foreground">
          · partial
        </span>
      )}
      {status === "carried_forward" && (
        <span className="ml-1 text-xs text-muted-foreground/70">
          · carried forward
        </span>
      )}
    </span>
  );
}

/** The household months: settlement, then spending (both people's when `all`). */
export function HouseholdMonthHistory({
  entries,
  personNames,
  all,
}: {
  entries: MonthHistoryEntryResponse[];
  personNames: Map<string, string>;
  all: boolean;
}) {
  return (
    <MonthHistory
      description="Track spending and settlement status across months"
      entries={entries}
      columns={[
        {
          header: "Settlement",
          cell: (entry) => (
            <SettlementCell entry={entry} personNames={personNames} />
          ),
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
