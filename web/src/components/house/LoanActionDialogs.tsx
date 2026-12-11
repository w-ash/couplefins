import { useState } from "react";
import {
  useCloseLoan,
  useDeleteLoan,
  useUpdateLoanStatement,
} from "@/api/generated/house/house";
import type { LoanResponse } from "@/api/generated/model";
import { ConfirmDialog, Dialog, DialogForm } from "@/components/Dialog";
import { TextField } from "@/components/form";
import { formatCurrency, localISODate } from "@/lib/format";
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
  return (
    <DialogForm
      onSubmit={() =>
        mutation.mutate({
          loanId: loan.id,
          data: { balance: Number(balance), as_of: asOf },
        })
      }
      canSave={balance.trim() !== "" && Number(balance) >= 0 && asOf !== ""}
      mutation={mutation}
      errorFallback="Failed to update the statement"
      submitLabel="Save statement"
      onCancel={onClose}
    >
      <TextField
        label="Balance"
        type="number"
        min={0}
        step="0.01"
        value={balance}
        onChange={setBalance}
      />
      <TextField label="As of" type="date" value={asOf} onChange={setAsOf} />
    </DialogForm>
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
    <DialogForm
      onSubmit={() =>
        mutation.mutate({ loanId: loan.id, data: { closed_on: closedOn } })
      }
      canSave={closedOn !== ""}
      mutation={mutation}
      errorFallback="Failed to close the loan"
      submitLabel="Close loan"
      onCancel={onClose}
    >
      <TextField
        label="Closed on"
        type="date"
        value={closedOn}
        onChange={setClosedOn}
      />
    </DialogForm>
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
