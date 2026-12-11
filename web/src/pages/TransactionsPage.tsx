import { ArrowLeftRight, Upload } from "lucide-react";
import { useEffect, useRef } from "react";
import { useSearchParams } from "react-router";
import { useGetReconciliation } from "@/api/generated/reconciliation/reconciliation";
import { DateRangePicker } from "@/components/DateRangePicker";
import { Loaded, Page } from "@/components/Page";
import { EmptyStateActions, PageEmpty } from "@/components/PageStates";
import { TransactionFilterBar } from "@/components/transactions/TransactionFilterBar";
import { TransactionsHeaderCards } from "@/components/transactions/TransactionsHeaderCards";
import { TransactionTable } from "@/components/transactions/TransactionTable";
import { useTransactionLookups } from "@/components/transactions/useTransactionLookups";
import {
  formatRangeLabel,
  monthStartEnd,
  useDateRange,
} from "@/lib/date-range";
import { useIdentityStore } from "@/lib/identity";
import { useTransactionFilters } from "@/lib/transaction-filters";

export function TransactionsPage() {
  const [searchParams] = useSearchParams();
  const { startDate, endDate, setDateRange, singleMonth } = useDateRange();
  const didAutoRedirect = useRef(false);
  const lookups = useTransactionLookups();
  const currentPersonId = useIdentityStore((s) => s.currentPersonId);

  // Scope filters on the client, so switching scope is instant.
  const query = useGetReconciliation(
    { start_date: startDate, end_date: endDate, scope: "all" },
    { query: { refetchInterval: 5_000 } },
  );
  const data = query.data;
  const filters = useTransactionFilters(
    data?.transactions ?? [],
    lookups.groupOf,
    currentPersonId,
  );

  // A visit that names no period opens on the latest month with data.
  const latestMonth = data?.latest_transaction_month;
  const shouldRedirectToLatest =
    !searchParams.has("startDate") &&
    !searchParams.has("year") &&
    !didAutoRedirect.current &&
    data !== undefined &&
    data.transactions.length === 0 &&
    latestMonth != null &&
    (latestMonth.year !== singleMonth?.year ||
      latestMonth.month !== singleMonth?.month);

  useEffect(() => {
    if (shouldRedirectToLatest && latestMonth) {
      didAutoRedirect.current = true;
      setDateRange(monthStartEnd(latestMonth.year, latestMonth.month));
    }
  }, [shouldRedirectToLatest, latestMonth, setDateRange]);

  const periodLabel = formatRangeLabel(startDate, endDate);

  return (
    <Page
      width="5xl"
      icon={<ArrowLeftRight className="size-6" />}
      title="Transactions"
      actions={
        <DateRangePicker
          startDate={startDate}
          endDate={endDate}
          setDateRange={setDateRange}
        />
      }
    >
      <Loaded
        query={{
          ...query,
          isLoading: query.isLoading || shouldRedirectToLatest,
        }}
        label="Loading transactions..."
      >
        {(data) =>
          data.transactions.length === 0 ? (
            <PageEmpty
              icon={<Upload />}
              heading={`No transactions for ${periodLabel}`}
              description="Upload a CSV to see transactions."
              action={
                <EmptyStateActions
                  view={
                    singleMonth
                      ? {
                          latestMonth: data.latest_transaction_month,
                          currentYear: singleMonth.year,
                          currentMonth: singleMonth.month,
                          path: "transactions",
                        }
                      : undefined
                  }
                />
              }
            />
          ) : (
            <div className="space-y-4">
              <TransactionsHeaderCards
                data={data}
                filters={filters}
                currentPersonId={currentPersonId}
                personNames={lookups.personNames}
                periodLabel={periodLabel}
                singleMonth={singleMonth}
              />
              <TransactionFilterBar filters={filters} lookups={lookups} />
              {filters.filtered.length === 0 && (
                <p className="py-8 text-center text-sm text-muted-foreground">
                  No transactions match the current filters.
                </p>
              )}
              <TransactionTable
                transactions={filters.filtered}
                lookups={lookups}
                isFinalized={data.is_finalized === true}
                sort={filters.sort}
                onSort={filters.setSort}
              />
            </div>
          )
        }
      </Loaded>
    </Page>
  );
}
