import {
  ArrowRight,
  HandCoins,
  LayoutDashboard,
  Lock,
  PieChart,
  Upload,
} from "lucide-react";
import { useMemo } from "react";
import { Link } from "react-router";
import { useGetDashboard } from "@/api/generated/dashboard/dashboard";
import type { DashboardResponse } from "@/api/generated/model";
import { BudgetAlerts } from "@/components/dashboard/BudgetAlerts";
import {
  HouseholdMonthHistory,
  PersonalMonthHistory,
} from "@/components/dashboard/MonthHistory";
import { SettlementHero } from "@/components/dashboard/SettlementHero";
import { Loaded, Page } from "@/components/Page";
import { EmptyStateActions, PageEmpty } from "@/components/PageStates";
import { SegmentedControl } from "@/components/SegmentedControl";
import { StatsGrid } from "@/components/StatsGrid";
import { ToneBadge } from "@/components/ToneBadge";
import { UnmappedCategoriesWarning } from "@/components/UnmappedCategoriesWarning";
import { UploadStatusRow } from "@/components/UploadStatusRow";
import {
  buildSettlementLabel,
  currentYear,
  formatCurrency,
  formatMonthYear,
  SHORT_MONTHS,
} from "@/lib/format";
import { actionLinkClass } from "@/lib/input-styles";
import {
  DASHBOARD_SCOPE_OPTIONS,
  type DashboardScope,
  useDashboardScopeParam,
} from "@/lib/person-scope";
import { usePersonMaps } from "@/lib/persons";

function timeLabels(data: DashboardResponse) {
  const year = data.current_month_year;
  const month = data.current_month_month;
  return {
    thisMonth: formatMonthYear(year, month),
    ytdRange: `Jan\u2013${SHORT_MONTHS[month - 1]} ${year}`,
  };
}

type Stat = { label: string; value: string; description: string };

/** The stat tiles each scope shows; the time labels name the month and the year to it. */
const STATS_BY_SCOPE: Record<
  DashboardScope,
  (
    data: DashboardResponse,
    time: { thisMonth: string; ytdRange: string },
    personNames: Map<string, string>,
  ) => Stat[]
> = {
  household: (data, { thisMonth, ytdRange }, personNames) => [
    {
      label: "Household spending",
      value: formatCurrency(data.household_spending_month),
      description: `All expenses in the household budget, ${thisMonth}`,
    },
    {
      label: "Household YTD",
      value: formatCurrency(data.household_spending_ytd),
      description: `Cumulative household spending, ${ytdRange}`,
    },
    {
      label: "YTD balance",
      value: buildSettlementLabel(data.ytd_net_settlement, personNames),
      description: `Net settlement, ${ytdRange}`,
    },
    {
      label: "Settled this year",
      value: formatCurrency(data.ytd_total_settled),
      description: "Payments recorded between you",
    },
  ],
  personal: (data, { thisMonth, ytdRange }) => [
    {
      label: "My spending",
      value: formatCurrency(data.my_spending_month ?? 0),
      description: `My share of household + my personal, ${thisMonth}`,
    },
    {
      label: "Household share",
      value: formatCurrency(data.my_household_share_month ?? 0),
      description: "My portion of household expenses",
    },
    {
      label: "Personal only",
      value: formatCurrency(data.my_personal_spending_month ?? 0),
      description: "Personal spending I paid",
    },
    {
      label: "My spending YTD",
      value: formatCurrency(data.my_spending_ytd ?? 0),
      description: `All my spending, ${ytdRange}`,
    },
  ],
  all: (data, { thisMonth, ytdRange }, personNames) => [
    {
      label: "Total spending",
      value: formatCurrency(data.total_all_spending_month ?? 0),
      description: `Household + all personal from both people, ${thisMonth}`,
    },
    {
      label: "Household portion",
      value: formatCurrency(data.household_spending_month),
      description: "All expenses in the household budget",
    },
    {
      label: "YTD balance",
      value: buildSettlementLabel(data.ytd_net_settlement, personNames),
      description: `Net settlement, ${ytdRange}`,
    },
    {
      label: "Total spending YTD",
      value: formatCurrency(data.total_all_spending_ytd ?? 0),
      description: `All spending from both people, ${ytdRange}`,
    },
  ],
};

const EMPTY_MESSAGES: Record<DashboardScope, string> = {
  household: "Upload a CSV to see your household spending.",
  personal: "Upload a CSV to see your spending.",
  all: "Upload a CSV to get started.",
};

function isEmpty(data: DashboardResponse): boolean {
  return (
    data.current_month_transaction_count === 0 &&
    data.month_history.length === 0 &&
    !data.personal_month_history?.length
  );
}

function QuickActions({ scope }: { scope: DashboardScope }) {
  const scopeParam = scope === "personal" ? "?scope=personal" : "";
  return (
    <div className="flex flex-col gap-2 sm:flex-row sm:gap-3">
      <Link to="/upload" className={actionLinkClass}>
        <Upload className="size-4" />
        Upload CSV
      </Link>
      {scope === "personal" ? (
        <Link to={`/budget${scopeParam}`} className={actionLinkClass}>
          <PieChart className="size-4" />
          View Budget
        </Link>
      ) : (
        <Link to="/settle" className={actionLinkClass}>
          <HandCoins className="size-4" />
          Settle Up
        </Link>
      )}
      <Link to={`/transactions${scopeParam}`} className={actionLinkClass}>
        View Transactions
        <ArrowRight className="size-4" />
      </Link>
    </div>
  );
}

export function DashboardPage() {
  const [scope, setScope] = useDashboardScopeParam();
  // Always send the browser's local year — the dashboard has no date
  // picker, so it defaults to "now," and a UTC default would show an
  // empty next-year dashboard for the entire evening of Dec 31.
  const params = useMemo(
    () =>
      scope === "household"
        ? { year: currentYear() }
        : { year: currentYear(), scope },
    [scope],
  );

  const query = useGetDashboard(params, {
    query: { refetchInterval: 5_000 },
  });
  const { personNames, getPersonColor } = usePersonMaps(query.data?.persons);

  return (
    <Page
      width="5xl"
      icon={<LayoutDashboard className="size-6" />}
      title="Dashboard"
      badge={
        query.data?.is_finalized && (
          <ToneBadge tone="primary" icon={Lock}>
            Locked
          </ToneBadge>
        )
      }
    >
      <div className="mb-6">
        <SegmentedControl<DashboardScope>
          options={DASHBOARD_SCOPE_OPTIONS}
          value={scope}
          onChange={setScope}
          size="sm"
        />
      </div>

      <Loaded query={query} label="Loading dashboard...">
        {(data) =>
          isEmpty(data) ? (
            <PageEmpty
              icon={<Upload />}
              heading={`No data for ${formatMonthYear(data.current_month_year, data.current_month_month, "long")}`}
              description={EMPTY_MESSAGES[scope]}
              action={<EmptyStateActions />}
            />
          ) : (
            <div className="space-y-6">
              <SettlementHero data={data} />

              <UploadStatusRow
                statuses={data.upload_statuses}
                getPersonColor={getPersonColor}
              />

              <StatsGrid
                stats={STATS_BY_SCOPE[scope](
                  data,
                  timeLabels(data),
                  personNames,
                )}
              />

              <QuickActions scope={scope} />

              {scope === "personal" && (
                <BudgetAlerts alerts={data.budget_alerts ?? []} />
              )}

              {scope === "personal" && data.personal_month_history ? (
                <PersonalMonthHistory entries={data.personal_month_history} />
              ) : (
                <HouseholdMonthHistory
                  entries={data.month_history}
                  personNames={personNames}
                  all={scope === "all"}
                />
              )}

              {scope !== "personal" && (
                <UnmappedCategoriesWarning
                  categories={data.unmapped_categories}
                />
              )}
            </div>
          )
        }
      </Loaded>
    </Page>
  );
}
