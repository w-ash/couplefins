import { useState } from "react";
import type { LedgerYearResponse } from "@/api/generated/model";
import { useWaiveSettlement } from "@/api/generated/settlements/settlements";
import { Button } from "@/components/Button";
import { ConfirmDialog } from "@/components/Dialog";
import type { People } from "@/components/settle/people";
import { formatCurrency } from "@/lib/format";
import { useInvalidate } from "@/lib/query-keys";

/** Waives the selected year's balance after a confirm. */
export function WaiveAction({
  yearRow,
  people,
  onWaived,
}: {
  yearRow: LedgerYearResponse | null;
  people: People;
  onWaived: (warnings: string[]) => void;
}) {
  const [confirmOpen, setConfirmOpen] = useState(false);
  const invalidate = useInvalidate("settlements");

  const mutation = useWaiveSettlement({
    mutation: {
      onSuccess: (response) => {
        setConfirmOpen(false);
        onWaived(response.warnings);
        invalidate();
      },
    },
  });

  const balance = yearRow?.balance ?? null;
  if (!yearRow || !balance) return null;

  const year = yearRow.year;
  const fromName = people.getPersonName(balance.from_person_id);
  const toName = people.getPersonName(balance.to_person_id);
  const amount = formatCurrency(balance.amount);

  return (
    <div className="flex flex-col gap-3 rounded-lg border border-border-muted px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
      <div>
        <p className="text-sm text-muted-foreground">
          Waive {fromName}'s {year} balance
        </p>
        <p className="text-xs text-muted-foreground/70">
          Clears {amount} from {year} only. Undo by deleting the waiver.
        </p>
      </div>
      <Button
        variant="secondary"
        size="sm"
        onClick={() => setConfirmOpen(true)}
      >
        Waive Balance
      </Button>
      <ConfirmDialog
        open={confirmOpen}
        onClose={() => setConfirmOpen(false)}
        title={`Waive the ${year} balance?`}
        confirmLabel="Waive Balance"
        mutation={mutation}
        errorFallback="Failed to waive balance"
        onConfirm={() =>
          mutation.mutate({
            data: {
              waive_year: year,
              from_person_id: balance.from_person_id,
              to_person_id: balance.to_person_id,
              notes: `${year} balance waived`,
            },
          })
        }
      >
        {fromName} owes {toName} {amount} for {year}. Waiving clears it; other
        years stay open.
      </ConfirmDialog>
    </div>
  );
}
