import { useEnumParam } from "@/hooks/useEnumParam";
import { PERSON_SCOPE_OPTIONS, usePersonScopeParam } from "@/lib/person-scope";

export type ViewMode = "monthly" | "ytd";
export type SortMode = "urgency" | "spending" | "name";

/** The person lens, with the personal option named for a budget. */
export const BUDGET_SCOPE_OPTIONS = PERSON_SCOPE_OPTIONS.map((o) =>
  o.value === "personal" ? { ...o, label: "My Budget" } : o,
);

export const VIEW_OPTIONS: { value: ViewMode; label: string }[] = [
  { value: "monthly", label: "Monthly" },
  { value: "ytd", label: "Year to date" },
];

export const SORT_OPTIONS: { value: SortMode; label: string }[] = [
  { value: "urgency", label: "Urgency" },
  { value: "spending", label: "Spending" },
  { value: "name", label: "Name" },
];

const VIEW_MODES = new Set(VIEW_OPTIONS.map((o) => o.value));
const SORT_MODES = new Set(SORT_OPTIONS.map((o) => o.value));

export function useBudgetFilters() {
  const [scope, setScope] = usePersonScopeParam();
  const [viewMode, setViewMode] = useEnumParam("view", VIEW_MODES, "monthly");
  const [sortMode, setSortMode] = useEnumParam("sort", SORT_MODES, "urgency");

  return { scope, setScope, viewMode, setViewMode, sortMode, setSortMode };
}
