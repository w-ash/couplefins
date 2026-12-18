import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  HandCoins,
  Lock,
} from "lucide-react";
import { type ReactNode, useMemo } from "react";
import { Link } from "react-router";
import type {
  MonthSettlementStatus,
  OwedAmountResponse,
  ReconciliationResponse,
  SettleUpDataResponse,
} from "@/api/generated/model";
import { useGetSettleUpData } from "@/api/generated/settlements/settlements";
import { Card } from "@/components/Card";
import { InfoPopover } from "@/components/InfoPopover";
import { Loaded } from "@/components/Page";
import { cn } from "@/lib/cn";
import {
  buildSettlementLabel,
  formatCurrency,
  MONTHS,
  plural,
} from "@/lib/format";
import { textLinkClass } from "@/lib/input-styles";
import { findMonth, settlementsTouching } from "@/lib/ledger";
import {
  bucketTransactions,
  isSpendingRow,
  SCOPE_LABELS,
  sumMyShares,
  sumNet,
  type TransactionFilters,
} from "@/lib/transaction-filters";

type Month = { year: number; month: number };

const figureClass = "text-lg font-semibold tabular-nums";

/** The small line under a card's figure. */
function Caption({ children }: { children: ReactNode }) {
  return (
    <p className="flex flex-wrap items-center gap-x-1.5 gap-y-1 text-[11px] leading-tight text-muted-foreground">
      {children}
    </p>
  );
}

/** The period's settlement balance, what was imported, and the total in view. */
export function TransactionsHeaderCards({
  data,
  filters,
  currentPersonId,
  personNames,
  periodLabel,
  singleMonth,
}: {
  data: ReconciliationResponse;
  filters: TransactionFilters;
  currentPersonId: string | null;
  personNames: Map<string, string>;
  periodLabel: string;
  singleMonth: Month | null;
}) {
  return (
    <div className="grid gap-3 sm:grid-cols-3">
      <CardShell
        label={
          singleMonth ? `${MONTHS[singleMonth.month - 1]} balance` : "Balance"
        }
        info={<SettlementInfo singleMonth={singleMonth !== null} />}
      >
        {singleMonth ? (
          <MonthBalance
            month={singleMonth}
            personNames={personNames}
            filters={filters}
            canFilter={data.transactions.some((tx) => tx.is_settlement)}
          />
        ) : (
          <>
            <p className={cn(figureClass, "text-muted-foreground")}>—</p>
            <Caption>Select a single month to see settlement balance</Caption>
          </>
        )}
      </CardShell>
      <ImportedCard
        data={data}
        currentPersonId={currentPersonId}
        periodLabel={periodLabel}
      />
      <InViewCard
        data={data}
        filters={filters}
        currentPersonId={currentPersonId}
        periodLabel={periodLabel}
      />
    </div>
  );
}

function MonthBalance({
  month,
  personNames,
  filters,
  canFilter,
}: {
  month: Month;
  personNames: Map<string, string>;
  filters: TransactionFilters;
  /** True when the period has linked settlement rows to filter to. */
  canFilter: boolean;
}) {
  const query = useGetSettleUpData(month, {
    query: { refetchInterval: 5_000 },
  });
  return (
    <>
      <Loaded
        query={query}
        label="Loading balance..."
        inline
        errorFallback="Could not load the balance."
      >
        {(settleUp) => (
          <SettlementBalance
            settleUp={settleUp}
            personNames={personNames}
            filters={filters}
            canFilter={canFilter}
          />
        )}
      </Loaded>
      <Link
        to={`/settle?${new URLSearchParams({
          year: String(month.year),
          month: String(month.month),
        })}`}
        className={cn(
          textLinkClass,
          "mt-1 inline-flex items-center gap-0.5 text-[11px]",
        )}
      >
        View on Settle Up
        <ArrowRight className="size-3" />
      </Link>
    </>
  );
}

function SettlementBalance({
  settleUp,
  personNames,
  filters,
  canFilter,
}: {
  settleUp: SettleUpDataResponse;
  personNames: Map<string, string>;
  filters: TransactionFilters;
  canFilter: boolean;
}) {
  // The month's precomputed row, the same one Settle Up shows; no row means no
  // settlement activity.
  const row = findMonth(settleUp.months, settleUp.year, settleUp.month);
  const balance = row?.balance ?? null;
  const active = canFilter && filters.settlement;
  const description = settlementDescription({
    status: row?.status ?? "settled",
    charged: row?.charged ?? null,
    paid: row?.paid ?? null,
    coveringCount: settlementsTouching(
      settleUp.settlements,
      settleUp.year,
      settleUp.month,
    ).length,
  });

  return (
    <>
      <button
        type="button"
        onClick={() => filters.setSettlement(!filters.settlement)}
        disabled={!canFilter}
        aria-pressed={canFilter ? filters.settlement : undefined}
        className={cn(
          figureClass,
          "text-left",
          active
            ? "text-primary underline decoration-solid"
            : balance === null
              ? "text-positive"
              : "text-foreground",
          canFilter &&
            "decoration-dotted underline-offset-2 hover:underline focus-visible:underline focus-visible:outline-none",
        )}
        title={canFilter ? "Show the linked settlement rows below" : undefined}
      >
        {buildSettlementLabel(balance, personNames, { includeToName: true })}
      </button>
      {description && <Caption>{description}</Caption>}
    </>
  );
}

export function settlementDescription(args: {
  status: MonthSettlementStatus;
  charged: OwedAmountResponse | null;
  paid: OwedAmountResponse | null;
  coveringCount: number;
}): string | null {
  const { status, charged, paid, coveringCount } = args;
  if (status === "settled") {
    if (coveringCount > 0 && paid !== null) {
      return `Covered by ${plural("settlement", coveringCount)} · ${formatCurrency(paid.amount)} paid`;
    }
    if (charged === null) {
      return "No transactions to settle this period";
    }
    return "Fully covered";
  }
  if (charged === null) return null;
  if (status === "partially_settled" && paid !== null) {
    return `${formatCurrency(charged.amount)} charged · ${formatCurrency(paid.amount)} paid (${plural("settlement", coveringCount)})`;
  }
  return `${formatCurrency(charged.amount)} charged · no payments recorded`;
}

function ImportedCard({
  data,
  currentPersonId,
  periodLabel,
}: {
  data: ReconciliationResponse;
  currentPersonId: string | null;
  periodLabel: string;
}) {
  const buckets = useMemo(
    () => bucketTransactions(data.transactions, currentPersonId),
    [data.transactions, currentPersonId],
  );
  const pendingUploads = data.upload_statuses.filter((s) => !s.has_uploaded);
  const unmappedCount = data.unmapped_categories.length;

  return (
    <CardShell
      label="Imported"
      info={
        <ImportedInfo
          buckets={[
            ["Household", buckets.household],
            ["Personal (you)", buckets.personal],
            ["Spotted", buckets.spotted],
            ["Partner-paid", buckets.partnerPaid],
            ["Settlement", buckets.settlement],
            ["Transfer", buckets.transfer],
            ["Income", buckets.income],
            ["Excluded", buckets.excluded],
          ]}
          periodLabel={periodLabel}
        />
      }
    >
      <p className={cn(figureClass, "text-foreground")}>
        {plural("transaction", buckets.total.count)} ·{" "}
        {formatCurrency(buckets.total.amount)} imported
      </p>
      <Caption>
        {pendingUploads.length === 0 ? (
          <span className="inline-flex items-center gap-1 text-foreground">
            <CheckCircle2 className="size-3 text-positive" />
            Both uploaded
          </span>
        ) : (
          <span className="inline-flex items-center gap-1 text-warning-muted-foreground">
            <AlertTriangle className="size-3" />
            {plural("pending upload", pendingUploads.length)}
          </span>
        )}
        <span>·</span>
        {data.is_finalized ? (
          <span className="inline-flex items-center gap-1">
            <Lock className="size-3" />
            Finalized
          </span>
        ) : (
          <span>Open</span>
        )}
        {unmappedCount > 0 && (
          <>
            <span>·</span>
            <Link
              to="/budget#category-groups"
              className="inline-flex items-center gap-1 text-warning-muted-foreground underline underline-offset-2"
            >
              <AlertTriangle className="size-3" />
              {plural("unmapped", unmappedCount)}
            </Link>
          </>
        )}
      </Caption>
    </CardShell>
  );
}

function InViewCard({
  data,
  filters,
  currentPersonId,
  periodLabel,
}: {
  data: ReconciliationResponse;
  filters: TransactionFilters;
  currentPersonId: string | null;
  periodLabel: string;
}) {
  const spending = filters.filtered.filter(isSpendingRow);
  // Personal scope lists household splits at their full amount but counts
  // only the viewer's share, so the total matches Insights "My Spending".
  const showShares = filters.scope === "personal" && currentPersonId !== null;
  const total = showShares
    ? sumMyShares(spending, currentPersonId)
    : sumNet(spending);
  return (
    <CardShell label="In view" info={<InViewInfo periodLabel={periodLabel} />}>
      <p className={cn(figureClass, "text-foreground")}>
        {formatCurrency(total)}
      </p>
      <Caption>
        {filters.filtered.length} of {data.transactions.length} ·{" "}
        {SCOPE_LABELS[filters.scope]}
        {showShares && " · your share"}
      </Caption>
    </CardShell>
  );
}

function CardShell({
  label,
  info,
  children,
}: {
  label: string;
  info: ReactNode;
  children: ReactNode;
}) {
  return (
    <Card className="flex flex-col gap-1">
      <div className="flex items-center justify-between gap-2">
        <p className="text-xs font-medium text-muted-foreground">{label}</p>
        <InfoPopover label={`About ${label}`}>{info}</InfoPopover>
      </div>
      {children}
    </Card>
  );
}

function SettlementInfo({ singleMonth }: { singleMonth: boolean }) {
  return (
    <>
      <p>
        <strong>Formula:</strong> net of this period's split transactions — any
        split under 100%, household or personal — minus the payments recorded
        against this month. Matches this month's row on Settle Up.
      </p>
      {!singleMonth && (
        <p>
          Showing a date range, not a single month — select one month to see its
          balance.
        </p>
      )}
      <p>
        Click the figure above to filter the table to the{" "}
        <HandCoins className="inline size-3 text-primary" /> settlement rows
        you've linked.
      </p>
    </>
  );
}

function ImportedInfo({
  buckets,
  periodLabel,
}: {
  buckets: Array<readonly [string, { count: number; amount: number }]>;
  periodLabel: string;
}) {
  return (
    <>
      <p>
        Total transactions and dollar throughput imported for {periodLabel}.
        Bucket totals use absolute values (a $50 expense and a $50 refund both
        contribute $50 of throughput).
      </p>
      <ul className="space-y-0.5">
        {buckets
          .filter(([, stat]) => stat.count > 0)
          .map(([label, stat]) => (
            <li
              key={label}
              className="flex items-baseline justify-between gap-2 tabular-nums"
            >
              <span className="text-muted-foreground">{label}</span>
              <span className="text-foreground">
                {formatCurrency(stat.amount)} · {plural("tx", stat.count)}
              </span>
            </li>
          ))}
      </ul>
      <p className="text-muted-foreground">
        <strong>Spotted</strong> counts the items you fronted for your partner.
      </p>
    </>
  );
}

function InViewInfo({ periodLabel }: { periodLabel: string }) {
  return (
    <p>
      Net total of the spending rows matching the active filters. Refunds reduce
      the total; linked settlement transfers and Transfer- or Income-group rows
      don't count (money movement, not spending). Filter-scoped — changes as you
      adjust filters within {periodLabel}.
    </p>
  );
}
