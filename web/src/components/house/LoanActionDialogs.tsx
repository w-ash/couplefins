import { useState } from "react";
import { errorMessage } from "@/api/client";
import {
  useCloseLoan,
  useDeleteLoan,
  useUpdateLoanStatement,
} from "@/api/generated/house/house";
import type { LoanResponse } from "@/api/generated/model";
import { Button } from "@/components/Button";
import { ConfirmDialog, Dialog, DialogActions } from "@/components/Dialog";
import { InlineError } from "@/components/InlineError";
import { cn } from "@/lib/cn";
import { formatCurrency, localISODate } from "@/lib/format";
import { baseInputClass, fieldLabelClass } from "@/lib/input-styles";
import { useSaved } from "@/lib/query-keys";

function StatementForm({
  loan,
  onClose,
}: {
  loan: LoanResponse;
  onClose: () => void;
}) {
  const [balance, setBalance] = useState(String(loan.statement_balance));
  const [asOf, setAsOf] = useState(localISODate());
  const mutation = useUpdateLoanStatement(useSaved("house", onClose));
  const canSubmit =
    balance.trim() !== "" && Number(balance) >= 0 && asOf !== "";

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (!canSubmit) return;
        mutation.mutate({
          loanId: loan.id,
          data: { balance: Number(balance), as_of: asOf },
        });
      }}
    >
      <div className="space-y-3">
        <label className={fieldLabelClass}>
          Balance
          <input
            type="number"
            min={0}
            step="0.01"
            value={balance}
            onChange={(e) => setBalance(e.target.value)}
            className={cn("w-full", baseInputClass)}
          />
        </label>
        <label className={fieldLabelClass}>
          As of
          <input
            type="date"
            value={asOf}
            onChange={(e) => setAsOf(e.target.value)}
            className={cn("w-full", baseInputClass)}
          />
        </label>
      </div>
      {mutation.isError && (
        <div className="mt-3">
          <InlineError>
            {errorMessage(mutation.error, "Failed to update the statement")}
          </InlineError>
        </div>
      )}
      <DialogActions>
        <Button variant="secondary" onClick={onClose}>
          Cancel
        </Button>
        <Button
          type="submit"
          disabled={!canSubmit}
          loading={mutation.isPending}
        >
          Save statement
        </Button>
      </DialogActions>
    </form>
  );
}

function CloseForm({
  loan,
  onClose,
}: {
  loan: LoanResponse;
  onClose: () => void;
}) {
  const [closedOn, setClosedOn] = useState(localISODate());
  const mutation = useCloseLoan(useSaved("house", onClose));

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (closedOn === "") return;
        mutation.mutate({ loanId: loan.id, data: { closed_on: closedOn } });
      }}
    >
      <label className={fieldLabelClass}>
        Closed on
        <input
          type="date"
          value={closedOn}
          onChange={(e) => setClosedOn(e.target.value)}
          className={cn("w-full", baseInputClass)}
        />
      </label>
      {mutation.isError && (
        <div className="mt-3">
          <InlineError>
            {errorMessage(mutation.error, "Failed to close the loan")}
          </InlineError>
        </div>
      )}
      <DialogActions>
        <Button variant="secondary" onClick={onClose}>
          Cancel
        </Button>
        <Button
          type="submit"
          disabled={closedOn === ""}
          loading={mutation.isPending}
        >
          Close loan
        </Button>
      </DialogActions>
    </form>
  );
}

export type LoanAction = "statement" | "close" | "delete";

/** The small dialogs behind a loan card's statement, close and delete actions. */
export function LoanActionDialog({
  action,
  loan,
  onClose,
}: {
  action: LoanAction | null;
  loan: LoanResponse | null;
  onClose: () => void;
}) {
  const deletion = useDeleteLoan(useSaved("house", onClose));
  return (
    <>
      <Dialog
        open={action === "statement"}
        onClose={onClose}
        title="Update statement"
        subtitle={loan && `The balance on the latest ${loan.name} statement.`}
        size="sm"
      >
        {loan && <StatementForm loan={loan} onClose={onClose} />}
      </Dialog>
      <Dialog
        open={action === "close"}
        onClose={onClose}
        title="Close loan"
        subtitle={
          loan && `${loan.name} moves to past loans. Its history stays.`
        }
        size="sm"
      >
        {loan && <CloseForm loan={loan} onClose={onClose} />}
      </Dialog>
      <ConfirmDialog
        open={action === "delete"}
        onClose={onClose}
        title="Delete loan"
        confirmLabel="Delete loan"
        tone="destructive"
        mutation={deletion}
        errorFallback="Failed to delete the loan"
        onConfirm={() => loan && deletion.mutate({ loanId: loan.id })}
      >
        {loan &&
          `${loan.name}, ${formatCurrency(loan.balance)} owed. A loan with linked payments cannot be deleted; close it instead.`}
      </ConfirmDialog>
    </>
  );
}
