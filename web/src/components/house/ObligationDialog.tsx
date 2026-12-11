import { useState } from "react";
import {
  useCreateObligation,
  useUpdateObligation,
} from "@/api/generated/house/house";
import type {
  LoanResponse,
  ObligationKind,
  ObligationRecordResponse,
  ObligationResponse,
} from "@/api/generated/model";
import { Dialog, DialogForm } from "@/components/Dialog";
import {
  FieldGroup,
  LabelOptions,
  NamedOptions,
  Select,
  TextField,
} from "@/components/form";
import { OBLIGATION_KIND_LABELS } from "@/lib/house";
import { useSaved } from "@/lib/query-keys";

/** An obligation being edited; the record adds the fields figures omit. */
export interface EditingObligation {
  obligation: ObligationResponse;
  record: ObligationRecordResponse | undefined;
}

type LoanChoice = Pick<LoanResponse, "id" | "name">;

function ObligationForm({
  editing,
  loans,
  pastLoans,
  onClose,
}: {
  editing: EditingObligation | null;
  loans: LoanChoice[];
  pastLoans: LoanChoice[];
  onClose: () => void;
}) {
  const ob = editing?.obligation;
  const [kind, setKind] = useState<ObligationKind>(ob?.kind ?? "property_tax");
  const [description, setDescription] = useState(ob?.name ?? "");
  const [amount, setAmount] = useState(ob ? String(ob.amount) : "");
  const [isEstimate, setIsEstimate] = useState(ob?.is_estimate ?? false);
  const [dueOn, setDueOn] = useState(ob?.due ?? "");
  const [lateAfter, setLateAfter] = useState(ob?.late_after ?? "");
  const [paysFrom, setPaysFrom] = useState(ob?.pays_from ?? "");
  const [loanId, setLoanId] = useState(ob?.loan_id ?? "");
  const [notes, setNotes] = useState(editing?.record?.notes ?? "");

  const saved = useSaved("house", onClose);
  const create = useCreateObligation(saved);
  const update = useUpdateObligation(saved);
  const mutation = editing ? update : create;

  const canSubmit =
    description.trim() !== "" &&
    amount.trim() !== "" &&
    Number(amount) > 0 &&
    dueOn !== "" &&
    (kind !== "loan_payment" || loanId !== "");

  function save() {
    const data = {
      kind,
      description: description.trim(),
      amount: Number(amount),
      is_estimate: isEstimate,
      due_on: dueOn,
      late_after: lateAfter === "" ? null : lateAfter,
      pays_from: paysFrom.trim() === "" ? null : paysFrom.trim(),
      loan_id: kind === "loan_payment" && loanId !== "" ? loanId : null,
      notes: notes.trim(),
    };
    if (editing) {
      update.mutate({ obligationId: editing.obligation.id, data });
    } else {
      create.mutate({ data });
    }
  }

  return (
    <DialogForm
      onSubmit={save}
      canSave={canSubmit}
      mutation={mutation}
      errorFallback="Failed to save the obligation"
      submitLabel={editing ? "Save obligation" : "Record an obligation"}
      onCancel={onClose}
    >
      <Select
        label="Kind"
        value={kind}
        onChange={(v) => {
          setKind(v as ObligationKind);
          if (v !== "loan_payment") setLoanId("");
        }}
      >
        <LabelOptions labels={OBLIGATION_KIND_LABELS} />
      </Select>
      {kind === "loan_payment" && (
        <Select label="Loan" value={loanId} onChange={setLoanId}>
          <option value="">Choose a loan</option>
          <NamedOptions records={editing ? [...loans, ...pastLoans] : loans} />
        </Select>
      )}
      <TextField
        label="Description"
        value={description}
        onChange={setDescription}
      />
      <FieldGroup>
        <TextField
          label="Amount"
          type="number"
          min={0.01}
          step="0.01"
          value={amount}
          onChange={setAmount}
        />
        <label className="flex min-h-11 items-center gap-2 self-end text-sm font-medium text-foreground">
          <input
            type="checkbox"
            checked={isEstimate}
            onChange={(e) => setIsEstimate(e.target.checked)}
            className="size-4"
          />
          Estimate
        </label>
        <TextField label="Due" type="date" value={dueOn} onChange={setDueOn} />
        <TextField
          label="Late after (optional)"
          type="date"
          value={lateAfter}
          onChange={setLateAfter}
        />
      </FieldGroup>
      <TextField
        label="Pays from (pot name, optional)"
        value={paysFrom}
        onChange={setPaysFrom}
      />
      <TextField label="Notes" value={notes} onChange={setNotes} multiline />
    </DialogForm>
  );
}

/** Dialog to record an obligation, or edit one. */
export function ObligationDialog({
  open,
  editing = null,
  loans,
  pastLoans = [],
  onClose,
}: {
  open: boolean;
  editing?: EditingObligation | null;
  loans: LoanChoice[];
  pastLoans?: LoanChoice[];
  onClose: () => void;
}) {
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={editing ? "Edit obligation" : "Record an obligation"}
      subtitle="Something that comes due, and the pot that pays it."
    >
      <ObligationForm
        editing={editing}
        loans={loans}
        pastLoans={pastLoans}
        onClose={onClose}
      />
    </Dialog>
  );
}
