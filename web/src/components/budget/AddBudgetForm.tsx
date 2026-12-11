import { Plus } from "lucide-react";
import { useState } from "react";
import { usePostBudget } from "@/api/generated/budgets/budgets";
import type { GroupBudgetStatusResponse } from "@/api/generated/model";
import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { Combobox } from "@/components/Combobox";
import { Field, FormError, TextField } from "@/components/form";
import { formatCurrency } from "@/lib/format";
import type { PersonScope } from "@/lib/person-scope";
import { useSaved } from "@/lib/query-keys";

/** Sets a budget for a group that has none this month. */
export function AddBudgetForm({
  groups,
  year,
  month,
  scope,
}: {
  // Groups with no budget; the synthetic Uncategorized row is never one.
  groups: (GroupBudgetStatusResponse & { group_id: string })[];
  year: number;
  month: number;
  scope: PersonScope;
}) {
  const [open, setOpen] = useState(false);
  const [groupId, setGroupId] = useState("");
  const [amount, setAmount] = useState("");
  const close = () => {
    setOpen(false);
    setGroupId("");
    setAmount("");
  };
  const save = usePostBudget(useSaved("budgets", close));

  if (groups.length === 0) return null;

  if (!open) {
    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="flex items-center gap-2 rounded-xl border border-dashed border-border px-4 py-3 text-sm text-muted-foreground transition-colors hover:border-primary hover:text-foreground"
      >
        <Plus className="size-4" />
        Add budget
      </button>
    );
  }

  const selected = groups.find((g) => g.group_id === groupId);
  const average = selected?.average_monthly_spending ?? 0;
  const includesPersonal =
    selected?.categories.some((c) => c.include_personal) ?? false;

  return (
    <div className="step-enter">
      <Card
        as="form"
        padding="compact"
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          const parsed = Number.parseFloat(amount);
          if (!groupId || !Number.isFinite(parsed) || parsed <= 0) return;
          save.mutate({
            data: {
              group_id: groupId,
              monthly_amount: parsed,
              year,
              month,
              is_personal: scope === "personal",
            },
          });
        }}
      >
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-[1fr_12rem]">
          <Field label="Category group">
            <Combobox
              mode="single"
              options={groups.map((g) => ({
                value: g.group_id,
                label: g.group_name,
              }))}
              value={groupId}
              onChange={(v) => setGroupId(v as string)}
              placeholder="Select group..."
              allowCreate={false}
            />
          </Field>
          <TextField
            label="Monthly amount"
            type="number"
            inputMode="decimal"
            step="0.01"
            min="0.01"
            value={amount}
            onChange={setAmount}
            placeholder={
              average > 0 ? `Avg: ${formatCurrency(average)}` : "0.00"
            }
            className="tabular-nums"
            required
          />
        </div>
        {average > 0 && (
          <p className="text-xs text-muted-foreground">
            Avg: {formatCurrency(average)}
            {includesPersonal &&
              ", including personal spending in categories set to Include personal"}
          </p>
        )}
        <FormError error={save.error} fallback="Failed to save the budget" />
        <div className="flex items-center gap-3">
          <Button variant="secondary" size="sm" onClick={close}>
            Cancel
          </Button>
          <Button type="submit" size="sm" loading={save.isPending}>
            Save Budget
          </Button>
        </div>
      </Card>
    </div>
  );
}
