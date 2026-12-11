import { useMemo } from "react";
import { useGetCategoryGroups } from "@/api/generated/category-groups/category-groups";
import type {
  CategoryGroupResponse,
  PersonResponse,
} from "@/api/generated/model";
import { useGetPersons } from "@/api/generated/persons/persons";
import { useGetTags } from "@/api/generated/transactions/transactions";
import type { ComboboxOption } from "@/components/Combobox";
import { usePersonMaps } from "@/lib/persons";

const NO_PERSONS: PersonResponse[] = [];
const NO_GROUPS: CategoryGroupResponse[] = [];
const NO_TAGS: string[] = [];

/** The persons, category groups and tags that the Transactions page reads and edits with. */
export function useTransactionLookups() {
  const { data: persons = NO_PERSONS } = useGetPersons();
  const { data: groups = NO_GROUPS } = useGetCategoryGroups();
  const { data: tags = NO_TAGS } = useGetTags();
  const { personNames, getPersonColor } = usePersonMaps(persons);

  return useMemo(
    () => ({
      persons,
      personNames,
      getPersonColor,
      groups,
      /** Category name to its group's name. */
      groupOf: new Map(
        groups.flatMap((g) => g.categories.map((c) => [c.name, g.name])),
      ),
      categoryOptions: groups.flatMap((g) =>
        g.categories.map(
          (c): ComboboxOption => ({
            value: c.name,
            label: c.name,
            group: g.name,
          }),
        ),
      ),
      tags,
      tagOptions: tags.map((t): ComboboxOption => ({ value: t, label: t })),
    }),
    [persons, personNames, getPersonColor, groups, tags],
  );
}

export type TransactionLookups = ReturnType<typeof useTransactionLookups>;
