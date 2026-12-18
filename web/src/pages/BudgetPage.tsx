import { Info, PieChart } from "lucide-react";
import { useMemo } from "react";
import { Link } from "react-router";
import { useGetBudgetOverview } from "@/api/generated/budgets/budgets";
import type {
  BudgetOverviewResponse,
  GroupBudgetStatusResponse,
} from "@/api/generated/model";
import { useGetPersons } from "@/api/generated/persons/persons";
import { AddBudgetForm } from "@/components/budget/AddBudgetForm";
import { type BudgetView, GroupRows } from "@/components/budget/BudgetGroupRow";
import { CopyBudgetsCard } from "@/components/budget/CopyBudgetsCard";
import { Card } from "@/components/Card";
import { CategoryMappingEditor } from "@/components/CategoryMappingEditor";
import { MonthPicker } from "@/components/MonthPicker";
import { Loaded, Page } from "@/components/Page";
import { PageEmpty } from "@/components/PageStates";
import { Section } from "@/components/Section";
import { SegmentedControl } from "@/components/SegmentedControl";
import { useScrollToHash } from "@/hooks/useScrollToHash";
import { sortStatuses, viewFigures } from "@/lib/budget";
import {
  BUDGET_SCOPE_OPTIONS,
  SORT_OPTIONS,
  useBudgetFilters,
  VIEW_OPTIONS,
  type ViewMode,
} from "@/lib/budget-filters";
import { useGroupIconMap } from "@/lib/categories";
import { cn } from "@/lib/cn";
import { stepMonth } from "@/lib/date-range";
import {
  currentMonth,
  currentYear,
  formatCurrency,
  MONTHS,
  useMonthYearParams,
  useResolvedPeriod,
} from "@/lib/format";
import { textLinkClass } from "@/lib/input-styles";
import { usePersonMaps } from "@/lib/persons";

/** The budget, spent and remaining totals, on one row at every width. */
function SummaryStats({
  data,
  viewMode,
}: {
  data: BudgetOverviewResponse;
  viewMode: ViewMode;
}) {
  const [budget, spent] =
    viewMode === "monthly"
      ? [data.total_monthly_budget, data.total_monthly_spent]
      : [data.total_ytd_budget, data.total_ytd_spent];
  const remaining = budget - spent;
  const stats = [
    { label: "Total budget", value: budget },
    { label: "Total spent", value: spent },
    { label: "Remaining", value: remaining },
  ];

  return (
    <Card as="section" padding="compact" aria-label="Totals">
      <dl className="grid grid-cols-3 divide-x divide-border-muted">
        {stats.map(({ label, value }) => (
          <div key={label} className="px-2 text-right first:pl-0 last:pr-0">
            <dt className="text-xs font-medium text-muted-foreground">
              {label}
            </dt>
            <dd
              className={cn(
                "mt-1 text-base font-semibold tabular-nums sm:text-lg",
                value < 0
                  ? "text-destructive-muted-foreground"
                  : "text-foreground",
              )}
            >
              {formatCurrency(value)}
            </dd>
          </div>
        ))}
      </dl>
    </Card>
  );
}

/** "Set up May" when a past month's next month has no budgets yet. */
function NextMonthLink({ data }: { data: BudgetOverviewResponse }) {
  const { year, month } = data;
  const isPast =
    year < currentYear() || (year === currentYear() && month < currentMonth());
  if (data.next_month_has_budgets !== false || !isPast) return null;
  const [ny, nm] = stepMonth(year, month, 1);
  return (
    <Link
      to={`/budget?year=${ny}&month=${nm}`}
      className={cn(textLinkClass, "text-sm")}
    >
      Set up {MONTHS[nm - 1]}
    </Link>
  );
}

export function BudgetPage() {
  const { year: urlYear, month: urlMonth } = useMonthYearParams();
  const { scope, setScope, viewMode, setViewMode, sortMode, setSortMode } =
    useBudgetFilters();

  // A URL without a month asks for the default view: the server answers with
  // the latest month that has spending.
  const query = useGetBudgetOverview({ year: urlYear, month: urlMonth, scope });
  const data = query.data;
  const { year, month, pickerValue } = useResolvedPeriod(data);
  useScrollToHash(!query.isLoading);

  const icons = useGroupIconMap();
  const { data: persons } = useGetPersons();
  const { getPersonIndex } = usePersonMaps(persons);
  const sourceBudgets = useMemo(
    () =>
      new Map(
        (data?.source_budgets ?? []).map((b) => [b.group_id, b.monthly_amount]),
      ),
    [data?.source_budgets],
  );
  // Sorting needs two budgeted groups to order.
  const budgetedCount =
    data?.group_statuses.filter((s) => s.monthly_budget != null).length ?? 0;
  const view: BudgetView = {
    viewMode,
    scope,
    year,
    month,
    icons,
    sourceBudgets,
    getPersonIndex,
  };

  return (
    <Page
      width="5xl"
      icon={<PieChart className="size-6" />}
      title="Budget"
      actions={
        <div className="flex items-center gap-3">
          {data && <NextMonthLink data={data} />}
          <MonthPicker value={pickerValue} />
        </div>
      }
    >
      <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-center">
        <SegmentedControl
          options={BUDGET_SCOPE_OPTIONS}
          value={scope}
          onChange={setScope}
          size="sm"
        />
        <SegmentedControl
          options={VIEW_OPTIONS}
          value={viewMode}
          onChange={setViewMode}
          size="sm"
        />
        {budgetedCount >= 2 && (
          <SegmentedControl
            options={SORT_OPTIONS}
            value={sortMode}
            onChange={setSortMode}
            size="sm"
          />
        )}
      </div>

      <Loaded query={query} label="Loading budgets...">
        {(data) => {
          const sorted = (budgeted: boolean) =>
            sortStatuses(
              data.group_statuses.filter(
                (s) => (s.monthly_budget != null) === budgeted,
              ),
              sortMode,
              viewMode,
            );
          // Only groups with spending: a $0 row gives no context.
          const unbudgeted = sorted(false).filter(
            (s) => viewFigures(s, viewMode).spent !== 0,
          );
          // Groups with no budget at all. The synthetic Uncategorized row
          // (group_id null) has no group behind it and can never take one.
          const budgetedIds = new Set(data.budgets.map((b) => b.group_id));
          const addable = data.group_statuses.filter(
            (s): s is GroupBudgetStatusResponse & { group_id: string } =>
              s.group_id != null && !budgetedIds.has(s.group_id),
          );

          return (
            <div className="space-y-6">
              <AddBudgetForm
                groups={addable}
                year={year}
                month={month}
                scope={scope}
              />

              {data.budgets.length === 0 ? (
                <>
                  {data.copyable_source ? (
                    <CopyBudgetsCard
                      source={data.copyable_source}
                      target={{ year, month }}
                    />
                  ) : (
                    <PageEmpty
                      icon={<PieChart />}
                      heading="Add your first budget"
                      description={`Use the form above to start tracking ${scope === "personal" ? "your personal" : "household"} spending.`}
                    />
                  )}
                  <GroupRows
                    title="Spending this month"
                    description="Context for setting your budget amounts"
                    statuses={unbudgeted}
                    view={view}
                  />
                </>
              ) : (
                <>
                  <SummaryStats data={data} viewMode={viewMode} />
                  <GroupRows statuses={sorted(true)} view={view} />
                  <GroupRows
                    title="Spending without a budget"
                    description="Groups with spending but no monthly target set"
                    statuses={unbudgeted}
                    view={view}
                  />
                  {data.spending_drift != null && (
                    <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
                      <Info className="size-3.5 shrink-0" />
                      Totals may be slightly off — check category mappings
                    </p>
                  )}
                </>
              )}
            </div>
          );
        }}
      </Loaded>

      <Section
        id="category-groups"
        title="Category Groups"
        description="Map Monarch categories to budget groups"
        className="mt-6"
      >
        <CategoryMappingEditor />
      </Section>
    </Page>
  );
}
