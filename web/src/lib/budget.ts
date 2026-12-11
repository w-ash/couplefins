import type {
  CategorySpendResponse,
  GroupBudgetStatusResponse,
} from "@/api/generated/model";
import type { SortMode, ViewMode } from "@/lib/budget-filters";

/** A group's budget, spending, health and categories for the month or the year to date. */
export function viewFigures(
  status: GroupBudgetStatusResponse,
  viewMode: ViewMode,
): {
  budget: number | null;
  spent: number;
  health: string | null;
  categories: CategorySpendResponse[];
} {
  return viewMode === "monthly"
    ? {
        budget: status.monthly_budget,
        spent: status.monthly_spent,
        health: status.monthly_health,
        categories: status.categories,
      }
    : {
        budget: status.ytd_budget,
        spent: status.ytd_spent,
        health: status.ytd_health,
        // Includes categories with spending in earlier months only.
        categories: status.ytd_categories ?? [],
      };
}

const HEALTH_ORDER: Record<string, number> = {
  over_budget: 0,
  near_limit: 1,
  on_track: 2,
};

/** Groups in the order `mode` asks for; urgency is worst health first, then most spent. */
export function sortStatuses(
  statuses: GroupBudgetStatusResponse[],
  mode: SortMode,
  viewMode: ViewMode,
): GroupBudgetStatusResponse[] {
  const rank = (s: GroupBudgetStatusResponse) => {
    const { health } = viewFigures(s, viewMode);
    return health ? (HEALTH_ORDER[health] ?? 3) : 3;
  };
  const spent = (s: GroupBudgetStatusResponse) =>
    viewFigures(s, viewMode).spent;
  return [...statuses].sort((a, b) => {
    if (mode === "name") return a.group_name.localeCompare(b.group_name);
    if (mode === "urgency" && rank(a) !== rank(b)) return rank(a) - rank(b);
    return spent(b) - spent(a);
  });
}
