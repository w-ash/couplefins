import { useMemo } from "react";
import { useGetCategoryGroups } from "@/api/generated/category-groups/category-groups";
import type { CategoryGroupResponse } from "@/api/generated/model";
import type { ComboboxOption } from "@/components/Combobox";
import { getCategoryGroupIcon } from "@/lib/category-icons";

export function useGroupIconMap(): Map<string, string | null> {
  const { data: categoryGroups } = useGetCategoryGroups();
  return useMemo(
    () => new Map((categoryGroups ?? []).map((g) => [g.id, g.icon])),
    [categoryGroups],
  );
}

export function useGroupOptions(
  groups: CategoryGroupResponse[],
): ComboboxOption[] {
  return useMemo(
    () =>
      groups.map((g) => {
        const Icon = getCategoryGroupIcon(g.icon);
        return {
          value: g.id,
          label: g.name,
          icon: <Icon className="size-4" />,
        };
      }),
    [groups],
  );
}

/** Every category as an option, under its group's name. */
export function categoryOptions(
  groups: CategoryGroupResponse[],
): ComboboxOption[] {
  return groups.flatMap((g) =>
    g.categories.map((c) => ({ value: c.name, label: c.name, group: g.name })),
  );
}

/** Category name to its group's name. */
export function categoryGroupNames(
  groups: CategoryGroupResponse[],
): Map<string, string> {
  return new Map(
    groups.flatMap((g) => g.categories.map((c) => [c.name, g.name])),
  );
}
