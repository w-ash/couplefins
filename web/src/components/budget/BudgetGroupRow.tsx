import { useState } from "react";
import { useDeleteBudget, usePutBudget } from "@/api/generated/budgets/budgets";
import { usePatchCategory } from "@/api/generated/category-groups/category-groups";
import type {
  CategorySpendResponse,
  GroupBudgetStatusResponse,
} from "@/api/generated/model";
import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { ConfirmDialog } from "@/components/Dialog";
import { ExpandChevron } from "@/components/ExpandChevron";
import { FormError } from "@/components/form";
import { ProgressBar } from "@/components/ProgressBar";
import { SectionHeader } from "@/components/SectionHeader";
import { viewFigures } from "@/lib/budget";
import type { ViewMode } from "@/lib/budget-filters";
import { getCategoryGroupIcon } from "@/lib/category-icons";
import { cn } from "@/lib/cn";
import { formatCurrency, formatMonthYear } from "@/lib/format";
import { getHealthStyle } from "@/lib/health-styles";
import { baseInputClass } from "@/lib/input-styles";
import type { PersonScope } from "@/lib/person-scope";
import { getPersonBarColor } from "@/lib/persons";
import { useSaved } from "@/lib/query-keys";

/** What every row on the page reads besides its own group. */
export interface BudgetView {
  viewMode: ViewMode;
  scope: PersonScope;
  year: number;
  month: number;
  icons: Map<string, string | null>;
  // Last month's amount per group id, for the change hint.
  sourceBudgets: Map<string, number>;
  getPersonIndex: (id: string) => number;
}

/** The share of each category, with its "Include personal" switch. */
function CategoryBreakdown({
  categories,
  spent,
  getPersonIndex,
}: {
  categories: CategorySpendResponse[];
  spent: number;
  getPersonIndex: (id: string) => number;
}) {
  const patchCategory = usePatchCategory(useSaved("category_groups"));
  const people = categories
    .flatMap((c) => (c.include_personal ? c.personal_amounts : []))
    .filter(
      (pa, i, all) => all.findIndex((x) => x.person_id === pa.person_id) === i,
    );
  const width = (part: number, whole: number) => ({
    width: `${(part / whole) * 100}%`,
  });

  return (
    <div className="mb-4 space-y-2">
      {categories.map((cat) => {
        const share = spent !== 0 ? (cat.total_amount / spent) * 100 : 0;
        const stacked =
          cat.include_personal &&
          cat.personal_amounts.length > 0 &&
          cat.total_amount > 0;
        return (
          <div key={cat.category}>
            <div className="flex items-center justify-between text-sm text-muted-foreground">
              <span className="flex items-center gap-2">
                {cat.category}
                <span className="text-xs tabular-nums">
                  {Math.round(share)}%
                </span>
              </span>
              <span className="flex items-center gap-3">
                <label className="flex min-h-11 cursor-pointer items-center gap-1.5 py-2 text-xs sm:min-h-0 sm:py-0">
                  <input
                    type="checkbox"
                    checked={cat.include_personal}
                    disabled={patchCategory.isPending}
                    onChange={(e) =>
                      patchCategory.mutate({
                        categoryName: cat.category,
                        data: { include_personal: e.target.checked },
                      })
                    }
                    className="size-3.5 rounded border-border accent-primary disabled:opacity-50"
                  />
                  Include personal
                </label>
                <span className="tabular-nums">
                  {formatCurrency(cat.total_amount)}
                </span>
              </span>
            </div>
            {stacked ? (
              <div className="mt-0.5 flex h-1 overflow-hidden rounded-full bg-muted">
                {cat.household_amount > 0 && (
                  <div
                    className="h-full bg-household"
                    style={width(cat.household_amount, cat.total_amount)}
                  />
                )}
                {cat.personal_amounts.map((pa) => (
                  <div
                    key={pa.person_id}
                    className={cn(
                      "h-full",
                      getPersonBarColor(getPersonIndex(pa.person_id)),
                    )}
                    style={width(pa.amount, cat.total_amount)}
                  />
                ))}
              </div>
            ) : (
              <div className="mt-0.5 h-0.5 rounded-full bg-muted">
                <div
                  className="h-0.5 rounded-full bg-household"
                  style={{ width: `${share}%` }}
                />
              </div>
            )}
          </div>
        );
      })}
      {people.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-3 text-xs text-muted-foreground">
          <span className="flex items-center gap-1.5">
            <span className="inline-block size-2 rounded-full bg-household" />
            Household
          </span>
          {people.map((pa) => (
            <span key={pa.person_id} className="flex items-center gap-1.5">
              <span
                className={cn(
                  "inline-block size-2 rounded-full",
                  getPersonBarColor(getPersonIndex(pa.person_id)),
                )}
              />
              {pa.person_name}
            </span>
          ))}
        </div>
      )}
      <FormError
        error={patchCategory.error}
        fallback="Failed to change the category"
      />
    </div>
  );
}

/** Edit and remove for a budgeted group. */
function BudgetActions({
  budgetId,
  monthlyBudget,
  lastBudget,
  title,
}: {
  budgetId: string;
  monthlyBudget: number;
  lastBudget: number | null;
  title: string;
}) {
  const [editValue, setEditValue] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const update = usePutBudget(useSaved("budgets", () => setEditValue(null)));
  const remove = useDeleteBudget(
    useSaved("budgets", () => setConfirmDelete(false)),
  );

  return (
    <div className="space-y-2 border-t border-border-muted pt-3">
      <div className="flex flex-wrap items-center gap-2">
        {editValue === null ? (
          <Button
            variant="secondary"
            size="sm"
            onClick={() => setEditValue(String(monthlyBudget))}
          >
            Edit amount
          </Button>
        ) : (
          <form
            className="flex flex-wrap items-center gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              const amount = Number.parseFloat(editValue);
              if (amount > 0) {
                update.mutate({ budgetId, data: { monthly_amount: amount } });
              }
            }}
          >
            <input
              type="number"
              inputMode="decimal"
              step="0.01"
              min="0.01"
              value={editValue}
              onChange={(e) => setEditValue(e.target.value)}
              className={cn("w-28 tabular-nums", baseInputClass)}
              aria-label="New budget amount"
            />
            <Button type="submit" size="sm" loading={update.isPending}>
              Save Budget
            </Button>
            <Button variant="quiet" onClick={() => setEditValue(null)}>
              Cancel
            </Button>
            {lastBudget != null && (
              <span className="text-xs text-muted-foreground">
                Last: {formatCurrency(lastBudget)}
              </span>
            )}
          </form>
        )}
        <Button
          variant="quiet"
          tone="destructive"
          onClick={() => setConfirmDelete(true)}
          className="ml-auto"
        >
          Remove budget
        </Button>
      </div>
      <FormError error={update.error} fallback="Failed to save the budget" />
      <ConfirmDialog
        open={confirmDelete}
        onClose={() => setConfirmDelete(false)}
        title={title}
        confirmLabel="Remove Budget"
        tone="destructive"
        mutation={remove}
        errorFallback="Failed to remove the budget"
        onConfirm={() => remove.mutate({ budgetId })}
      >
        Monthly tracking for this group will stop.
      </ConfirmDialog>
    </div>
  );
}

function BudgetGroupRow({
  status,
  view,
}: {
  status: GroupBudgetStatusResponse;
  view: BudgetView;
}) {
  const [expanded, setExpanded] = useState(false);
  const { viewMode, month } = view;
  const { budget, spent, health, categories } = viewFigures(status, viewMode);
  const healthStyle = getHealthStyle(health);
  const HealthIcon = healthStyle.icon;
  const GroupIcon = getCategoryGroupIcon(
    status.group_id ? (view.icons.get(status.group_id) ?? null) : null,
  );
  const lastBudget = status.group_id
    ? (view.sourceBudgets.get(status.group_id) ?? null)
    : null;
  const monthlyBudget = status.monthly_budget;
  const pct =
    budget != null && budget > 0 ? Math.min(100, (spent / budget) * 100) : 0;

  const hint = (() => {
    if (monthlyBudget == null) return null;
    if (viewMode === "ytd") {
      const n = status.budgeted_months;
      return n > 0 && n < month ? `${n} of ${month} months budgeted` : null;
    }
    if (lastBudget == null) return "New this month";
    const diff = monthlyBudget - lastBudget;
    if (diff === 0) return null;
    return `${diff > 0 ? "↑" : "↓"} ${formatCurrency(Math.abs(diff))} from last month`;
  })();

  const breakdown =
    view.scope === "personal" &&
    status.household_spending != null &&
    status.personal_spending != null
      ? {
          household: status.household_spending,
          personal: status.personal_spending,
        }
      : null;

  return (
    <Card padding="none" as="li">
      <button
        type="button"
        className="flex w-full items-center gap-3 px-4 py-3 text-left transition-colors hover:bg-muted/50"
        aria-expanded={expanded}
        aria-label={`${expanded ? "Collapse" : "Expand"} ${status.group_name}`}
        onClick={() => setExpanded(!expanded)}
      >
        <ExpandChevron expanded={expanded} />
        {/* Phones stack header, bar, amount; from sm the amount sits right. */}
        <div className="grid min-w-0 flex-1 gap-y-1.5 sm:grid-cols-[1fr_auto] sm:gap-x-4">
          <div>
            <div className="flex items-center gap-2">
              <GroupIcon className="size-4 shrink-0 text-muted-foreground" />
              <span className="text-sm font-medium text-foreground">
                {status.group_name}
              </span>
              {monthlyBudget != null && HealthIcon && (
                <span
                  className={cn(
                    "flex items-center gap-1 text-xs",
                    healthStyle.color,
                  )}
                >
                  <HealthIcon className={cn("size-4", healthStyle.iconColor)} />
                  {healthStyle.label}
                </span>
              )}
            </div>
            {hint && (
              <span className="text-xs text-muted-foreground">{hint}</span>
            )}
          </div>
          <span className="order-last text-sm tabular-nums sm:order-none sm:col-start-2 sm:row-span-2 sm:row-start-1 sm:self-center sm:text-right">
            <span className="text-foreground">{formatCurrency(spent)}</span>
            {monthlyBudget != null && budget != null && (
              <span className="text-muted-foreground">
                {" / "}
                {formatCurrency(budget)}
              </span>
            )}
            {breakdown && (
              <span className="block text-xs text-muted-foreground">
                (household: {formatCurrency(breakdown.household)} · personal:{" "}
                {formatCurrency(breakdown.personal)})
              </span>
            )}
          </span>
          {monthlyBudget != null && budget != null && (
            <ProgressBar pct={pct} barColor={healthStyle.barColor} showLabel />
          )}
        </div>
      </button>

      {/* Expanded content: a CSS grid transition. */}
      <div
        className="grid transition-[grid-template-rows] duration-200"
        style={{ gridTemplateRows: expanded ? "1fr" : "0fr" }}
      >
        <div className="overflow-hidden">
          <div className="border-t border-border-muted px-4 py-4">
            {categories.length > 0 && (
              <CategoryBreakdown
                categories={categories}
                spent={spent}
                getPersonIndex={view.getPersonIndex}
              />
            )}
            {monthlyBudget != null && status.budget_id && (
              <BudgetActions
                budgetId={status.budget_id}
                monthlyBudget={monthlyBudget}
                lastBudget={lastBudget}
                title={`Remove ${status.group_name} budget for ${formatMonthYear(view.year, month, "long")}?`}
              />
            )}
            {monthlyBudget == null && status.average_monthly_spending > 0 && (
              <p className="text-xs text-muted-foreground">
                Avg: {formatCurrency(status.average_monthly_spending)}/mo
              </p>
            )}
          </div>
        </div>
      </div>
    </Card>
  );
}

/** A list of group rows, under a heading when given one. */
export function GroupRows({
  title,
  description,
  statuses,
  view,
}: {
  title?: string;
  description?: string;
  statuses: GroupBudgetStatusResponse[];
  view: BudgetView;
}) {
  if (statuses.length === 0) return null;
  const rows = (
    <ul className="space-y-3">
      {statuses.map((status) => (
        <BudgetGroupRow
          // The synthetic Uncategorized row has no group id.
          key={status.group_id ?? "uncategorized"}
          status={status}
          view={view}
        />
      ))}
    </ul>
  );
  if (!title) return rows;
  return (
    <section>
      <SectionHeader title={title} description={description} />
      {rows}
    </section>
  );
}
