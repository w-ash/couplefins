import { useState } from "react";
import { Link } from "react-router";
import {
  useGetCategoryGroups,
  usePutCategoryMappings,
} from "@/api/generated/category-groups/category-groups";
import { Banner } from "@/components/Banner";
import { Combobox } from "@/components/Combobox";
import { useGroupOptions } from "@/lib/categories";
import { useInvalidate } from "@/lib/query-keys";

/**
 * Names the categories no group holds. Each one can be assigned to a group in place;
 * `compact` lists them with a link to Budget instead.
 */
export function UnmappedCategoriesWarning({
  categories,
  className,
  compact,
}: {
  categories: string[];
  className?: string;
  compact?: boolean;
}) {
  const { data: groups = [] } = useGetCategoryGroups();
  const groupOptions = useGroupOptions(groups);
  const invalidate = useInvalidate("category_groups");
  // An assigned category leaves the list at once, before the refetch lands.
  const [assigned, setAssigned] = useState<ReadonlySet<string>>(new Set());
  const assign = usePutCategoryMappings({
    mutation: {
      onSuccess: (_, { data }) => {
        invalidate();
        setAssigned(
          (prev) => new Set([...prev, ...data.mappings.map((m) => m.category)]),
        );
      },
    },
  });

  const visible = categories.filter((cat) => !assigned.has(cat));
  if (visible.length === 0) return null;

  return (
    <Banner
      tone="warning"
      className={className}
      title={`${visible.length} unmapped ${visible.length === 1 ? "category" : "categories"}`}
    >
      {compact || groups.length === 0 ? (
        <ul className="list-disc pl-4">
          {visible.map((cat) => (
            <li key={cat}>{cat}</li>
          ))}
        </ul>
      ) : (
        <div className="space-y-2">
          {visible.map((category) => (
            <div
              key={category}
              className="flex flex-col gap-2 sm:flex-row sm:items-center sm:gap-3"
            >
              <span className="min-w-0 flex-1 truncate text-sm text-warning-muted-foreground">
                {category}
              </span>
              <Combobox
                mode="single"
                options={groupOptions}
                value=""
                onChange={(groupId) =>
                  assign.mutate({
                    data: {
                      mappings: [{ category, group_id: groupId as string }],
                    },
                  })
                }
                disabled={assign.isPending}
                allowCreate={false}
                placeholder="Assign to group..."
                className="w-full sm:w-48"
              />
            </div>
          ))}
        </div>
      )}
      {compact && (
        <Link
          to="/budget#category-groups"
          className="mt-2 inline-block text-xs font-medium text-warning-muted-foreground underline underline-offset-2"
        >
          Fix in Budget
        </Link>
      )}
    </Banner>
  );
}
