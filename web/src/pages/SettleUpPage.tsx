import { keepPreviousData } from "@tanstack/react-query";
import { HandCoins, Upload } from "lucide-react";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router";
import type { LedgerMonthResponse } from "@/api/generated/model";
import { useGetSettleUpData } from "@/api/generated/settlements/settlements";
import { Card } from "@/components/Card";
import { InlineSuccess } from "@/components/InlineSuccess";
import { Loaded, Page } from "@/components/Page";
import { EmptyStateActions, PageEmpty } from "@/components/PageStates";
import { LedgerMonthList } from "@/components/settle/LedgerMonthList";
import { LinkSettlement } from "@/components/settle/LinkSettlement";
import { MonthDrilldown } from "@/components/settle/MonthDrilldown";
import { SettlementHistory } from "@/components/settle/SettlementHistory";
import { WaiveAction } from "@/components/settle/WaiveAction";
import { WarningList } from "@/components/settle/WarningList";
import { YearHero } from "@/components/settle/YearHero";
import { UploadStatusRow } from "@/components/UploadStatusRow";
import { useTemporary } from "@/hooks/useTemporary";
import { formatMonthYear, useMonthYear, useSetMonthParams } from "@/lib/format";
import {
  defaultLedgerYear,
  findMonth,
  ledgerMonthKey,
  ledgerYears,
  settlementsTouching,
} from "@/lib/ledger";
import { usePersonMaps } from "@/lib/persons";

export function SettleUpPage() {
  const { year, month } = useMonthYear();
  const [searchParams] = useSearchParams();
  const setMonth = useSetMonthParams();

  const query = useGetSettleUpData(
    { year, month },
    // keepPreviousData: drilling into a month refetches with new params, and
    // the year-level sections must not flash back to a loading state.
    { query: { refetchInterval: 5_000, placeholderData: keepPreviousData } },
  );
  const people = usePersonMaps(query.data?.persons);

  // The page summarizes a calendar year, apart from the month the ?year and
  // ?month params drill into. Until the reader picks a year it follows the
  // API's year rows, so a balance left from an earlier year is never hidden.
  const [pickedYear, setPickedYear] = useState<number | null>(null);

  // Waiving hides WaiveAction (the balance goes to zero), so its warnings
  // live here.
  const [waiveWarnings, setWaiveWarnings] = useTemporary<string[] | null>(
    null,
    8000,
  );

  const [linkedMessage, setLinkedMessage] = useTemporary<string | null>(
    null,
    4000,
  );

  const months = query.data?.months;
  const hasExplicitMonth =
    searchParams.has("year") || searchParams.has("month");

  // A deep link opens its month expanded; the bare page opens the current
  // month's row, or the newest row when the current month has no activity.
  useEffect(() => {
    if (!months || hasExplicitMonth || months.length === 0) return;
    if (findMonth(months, year, month)) return;
    setMonth(months[months.length - 1], { replace: true });
  }, [months, hasExplicitMonth, year, month, setMonth]);

  const rowForUrl = findMonth(months ?? [], year, month);
  const urlKey = rowForUrl ? ledgerMonthKey(rowForUrl) : null;
  const [collapsedKey, setCollapsedKey] = useState<string | null>(null);
  const expandedKey = urlKey !== collapsedKey ? urlKey : null;

  const toggle = (m: LedgerMonthResponse) => {
    const key = ledgerMonthKey(m);
    if (key === expandedKey) {
      setCollapsedKey(key);
      return;
    }
    setCollapsedKey(null);
    if (key !== urlKey) setMonth(m);
  };

  return (
    <Page width="5xl" icon={<HandCoins className="size-6" />} title="Settle Up">
      <Loaded query={query} label="Loading settle up data...">
        {(data) => {
          if (
            data.transaction_count === 0 &&
            data.settlements.length === 0 &&
            data.months.length === 0
          ) {
            return (
              <>
                <UploadStatusRow
                  statuses={data.upload_statuses}
                  getPersonColor={people.getPersonColor}
                />
                <PageEmpty
                  icon={<Upload />}
                  heading={`No transactions to settle for ${formatMonthYear(year, month, "long")}`}
                  description="Upload a CSV to get started with settlement."
                  action={
                    <EmptyStateActions
                      view={{
                        latestMonth: data.latest_transaction_month,
                        currentYear: year,
                        currentMonth: month,
                        path: "settle",
                      }}
                    />
                  }
                />
              </>
            );
          }

          const selectedYear = pickedYear ?? defaultLedgerYear(data.years);
          const yearRow =
            data.years.find((y) => y.year === selectedYear) ?? null;
          const monthsForYear = data.months.filter(
            (m) => m.year === selectedYear,
          );
          const drilldown = (m: { year: number; month: number }) => (
            <MonthDrilldown
              year={m.year}
              month={m.month}
              data={data}
              people={people}
            />
          );

          return (
            <div className="space-y-6">
              <YearHero
                years={ledgerYears(data.years)}
                yearRow={yearRow}
                selectedYear={selectedYear}
                onYearChange={setPickedYear}
                people={people}
              />

              {/* A selected month with no settlement activity still needs its
              audit, lock and export (US-CLOSE-1/2); the month list covers only
              months with activity. Skipped during the redirect to the newest
              row, so it does not flash. */}
              {!rowForUrl && (hasExplicitMonth || data.months.length === 0) && (
                <Card>
                  {data.months.length > 0 && (
                    <p className="mb-4 text-sm text-muted-foreground">
                      No settlement activity for{" "}
                      {formatMonthYear(year, month, "long")} — nothing to
                      settle, but you can still review and lock the month.
                    </p>
                  )}
                  <div className="space-y-4">{drilldown({ year, month })}</div>
                </Card>
              )}

              <LedgerMonthList
                months={monthsForYear}
                year={selectedYear}
                emptyLabel={
                  data.months.length > 0
                    ? `No settlement activity in ${selectedYear}.`
                    : undefined
                }
                settlements={data.settlements}
                expandedKey={expandedKey}
                onToggle={toggle}
                people={people}
                renderExpanded={drilldown}
              />

              <SettlementHistory
                settlements={settlementsTouching(
                  data.settlements,
                  selectedYear,
                )}
                year={selectedYear}
                persons={data.persons}
                people={people}
                latestTransactionMonth={data.latest_transaction_month}
              />

              <LinkSettlement
                key={`${selectedYear}-${yearRow?.balance?.amount ?? 0}-${data.settlements.length}`}
                data={data}
                yearRow={yearRow}
                monthsForYear={monthsForYear}
                drilledMonth={{ year, month }}
                people={people}
                onLinked={setLinkedMessage}
              />
              {/* Here, not in the card: recording a settlement remounts it. */}
              {linkedMessage && <InlineSuccess>{linkedMessage}</InlineSuccess>}

              <WaiveAction
                yearRow={yearRow}
                people={people}
                onWaived={(warnings) =>
                  setWaiveWarnings(warnings.length > 0 ? warnings : null)
                }
              />

              {waiveWarnings && (
                <div className="rounded-lg border border-border-muted px-4 py-3">
                  <WarningList warnings={waiveWarnings} />
                </div>
              )}
            </div>
          );
        }}
      </Loaded>
    </Page>
  );
}
