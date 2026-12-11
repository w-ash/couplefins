import { Clock, TrendingUp } from "lucide-react";
import { useMemo } from "react";
import { useGetSpendingTrends } from "@/api/generated/insights/insights";
import { Card } from "@/components/Card";
import { GroupBreakdownTable } from "@/components/insights/GroupBreakdownTable";
import { InsightsHeadline } from "@/components/insights/InsightsHeadline";
import { MonthlyStackChart } from "@/components/insights/MonthlyStackChart";
import { NotableList } from "@/components/insights/NotableList";
import { WhereTheMoneyWent } from "@/components/insights/WhereTheMoneyWent";
import { MonthPicker } from "@/components/MonthPicker";
import { Loaded, Page } from "@/components/Page";
import { EmptyStateActions, PageEmpty } from "@/components/PageStates";
import { SectionHeader } from "@/components/SectionHeader";
import { SegmentedControl } from "@/components/SegmentedControl";
import { useGroupIconMap } from "@/lib/categories";
import {
  MONTHS,
  useMonthYearParams,
  useResolvedPeriod,
  useSetMonthParams,
} from "@/lib/format";
import { useIdentityStore } from "@/lib/identity";
import {
  buildGroupRows,
  buildMonthlyStack,
  buildNotable,
  missingUploadNote,
  periodLabel,
} from "@/lib/insights-data";
import {
  INSIGHTS_PERIOD_OPTIONS,
  type InsightsPeriod,
  periodRange,
  useInsightsFilters,
} from "@/lib/insights-filters";
import { PERSON_SCOPE_OPTIONS, type PersonScope } from "@/lib/person-scope";
import { usePersonMaps } from "@/lib/persons";
import { assignGroupColors, type FlowContext } from "@/lib/spending-flow";

export function InsightsPage() {
  const { year: urlYear, month: urlMonth } = useMonthYearParams();
  const setMonth = useSetMonthParams();
  const { scope, setScope, period, setPeriod, groupBy } = useInsightsFilters();
  const isPersonal = scope === "personal";
  const currentPersonId = useIdentityStore((s) => s.currentPersonId);
  const groupIconMap = useGroupIconMap();

  // A URL without a month asks for the default view: the server answers
  // with the latest month that has spending. The comparison year is the
  // server's to pick — always the year before the one it resolved.
  const query = useGetSpendingTrends({ year: urlYear, month: urlMonth, scope });
  const data = query.data;
  const { year, month, pickerValue } = useResolvedPeriod(data);
  const { personNames, personIndexMap } = usePersonMaps(data?.persons);

  const ctx: FlowContext = useMemo(
    () => ({
      range: periodRange(year, month, period),
      scope,
      currentPersonId,
      personNames,
      personIndex: personIndexMap,
      groupColors: assignGroupColors(
        (data?.group_summaries ?? []).map((g) => g.group_id),
      ),
    }),
    [
      year,
      month,
      period,
      scope,
      currentPersonId,
      personNames,
      personIndexMap,
      data?.group_summaries,
    ],
  );

  const stack = useMemo(
    () => (data ? buildMonthlyStack(data, ctx) : null),
    [data, ctx],
  );
  const groupRows = useMemo(
    () => (data ? buildGroupRows(data, period, ctx) : []),
    [data, period, ctx],
  );
  const uploadNote = data ? missingUploadNote(data) : null;
  const notable = useMemo(
    () => (data && period === "month" ? buildNotable(data, ctx) : []),
    [data, period, ctx],
  );

  return (
    <Page
      width="5xl"
      icon={<TrendingUp className="size-6" />}
      title="Insights"
      actions={<MonthPicker value={pickerValue} />}
    >
      <div className="mb-6 flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:items-center sm:gap-3">
        <SegmentedControl<PersonScope>
          options={PERSON_SCOPE_OPTIONS}
          value={scope}
          onChange={setScope}
          size="sm"
        />
        <SegmentedControl<InsightsPeriod>
          options={INSIGHTS_PERIOD_OPTIONS}
          value={period}
          onChange={setPeriod}
          size="sm"
        />
        {isPersonal && (
          <p className="text-xs text-muted-foreground">
            Your share of household spending, your personal spending, and what
            your partner spotted for you
          </p>
        )}
      </div>

      <Loaded query={query} label="Loading spending insights...">
        {(data) =>
          data.group_summaries.length === 0 ? (
            <PageEmpty
              icon={<TrendingUp />}
              heading="No spending data"
              description={
                isPersonal
                  ? `No spending of yours found for ${year}.`
                  : `No household expenses found for ${year}.`
              }
              action={<EmptyStateActions />}
            />
          ) : (
            <div className="space-y-8">
              {uploadNote && (
                <p
                  role="status"
                  className="flex items-center gap-2 text-sm text-muted-foreground"
                >
                  <Clock className="size-4 shrink-0" aria-hidden />
                  {uploadNote}
                </p>
              )}
              <InsightsHeadline
                data={data}
                period={period}
                complete={uploadNote === null}
              />

              {/* A drill-down belongs to one view; a new view starts at every group. */}
              <WhereTheMoneyWent
                key={`${year}-${month}-${scope}-${period}-${groupBy}`}
                flow={period === "month" ? data.month_flow : data.ytd_flow}
                ctx={ctx}
                periodLabel={periodLabel(year, month, period)}
              />

              <section aria-labelledby="time-heading">
                <SectionHeader
                  id="time-heading"
                  title="Spending over time"
                  description={`Each bar is a month of ${year}; the dotted line is ${year - 1}. Click a bar to select that month.`}
                />
                <Card>
                  {stack && (
                    <MonthlyStackChart
                      stack={stack}
                      year={year}
                      selectedMonth={month}
                      onSelectMonth={(m) => setMonth({ year, month: m })}
                    />
                  )}
                  <div className="mt-4 border-t border-border-muted pt-3">
                    <GroupBreakdownTable
                      rows={groupRows}
                      iconMap={groupIconMap}
                      selectedMonth={month}
                    />
                  </div>
                </Card>
              </section>

              {notable.length > 0 && uploadNote === null && (
                <section aria-labelledby="notable-heading">
                  <SectionHeader
                    id="notable-heading"
                    title={`Notable in ${MONTHS[month - 1]}`}
                    description="The biggest swings against the last three months"
                  />
                  <Card padding="none">
                    <NotableList items={notable} />
                  </Card>
                </section>
              )}
            </div>
          )
        }
      </Loaded>
    </Page>
  );
}
