import { useEnumParam } from "@/hooks/useEnumParam";

/** The two-way lens shared by Budget, Dashboard, and Insights (Budget
 * relabels the personal option "My Budget"). */
export type PersonScope = "household" | "personal";

export const PERSON_SCOPE_OPTIONS: Array<{
  value: PersonScope;
  label: string;
}> = [
  { value: "household", label: "Household" },
  { value: "personal", label: "My Spending" },
];

/** The Dashboard's lens: the two person scopes, plus both people's spending. */
export type DashboardScope = PersonScope | "all";

export const DASHBOARD_SCOPE_OPTIONS: Array<{
  value: DashboardScope;
  label: string;
}> = [...PERSON_SCOPE_OPTIONS, { value: "all", label: "All" }];

const PERSON_SCOPES = new Set(PERSON_SCOPE_OPTIONS.map((o) => o.value));
const DASHBOARD_SCOPES = new Set(DASHBOARD_SCOPE_OPTIONS.map((o) => o.value));

/** URL `scope` param — same name, values, and default on every scoped page. */
export function usePersonScopeParam() {
  return useEnumParam("scope", PERSON_SCOPES, "household");
}

export function useDashboardScopeParam() {
  return useEnumParam("scope", DASHBOARD_SCOPES, "household");
}
