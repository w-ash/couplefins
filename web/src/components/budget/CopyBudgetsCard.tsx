import { CopyPlus } from "lucide-react";
import { useCopyBudgets } from "@/api/generated/budgets/budgets";
import type { MonthReference } from "@/api/generated/model";
import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { FormError } from "@/components/form";
import { PageEmpty } from "@/components/PageStates";
import { formatMonthYear } from "@/lib/format";
import { useSaved } from "@/lib/query-keys";

/** Offers last budgeted month's amounts to a month with none. */
export function CopyBudgetsCard({
  source,
  target,
}: {
  source: MonthReference;
  target: MonthReference;
}) {
  const copy = useCopyBudgets(useSaved("budgets"));
  return (
    <Card>
      <PageEmpty
        icon={<CopyPlus />}
        heading={`Copy budgets from ${formatMonthYear(source.year, source.month, "long")}`}
        description="Start with your previous amounts and adjust from there"
        action={
          <div className="flex flex-col items-center gap-3">
            <Button
              onClick={() =>
                copy.mutate({
                  data: {
                    source_year: source.year,
                    source_month: source.month,
                    target_year: target.year,
                    target_month: target.month,
                  },
                })
              }
              loading={copy.isPending}
              loadingText="Copying..."
              icon={<CopyPlus className="size-4" />}
            >
              Copy budgets
            </Button>
            <FormError error={copy.error} fallback="Failed to copy budgets" />
          </div>
        }
      />
    </Card>
  );
}
