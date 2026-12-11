import { useState } from "react";
import { useCreateLoan, useReplaceLoan } from "@/api/generated/house/house";
import type {
  LoanKind,
  LoanRecordResponse,
  LoanResponse,
} from "@/api/generated/model";
import { Dialog, DialogForm } from "@/components/Dialog";
import { FieldGroup, LabelOptions, Select, TextField } from "@/components/form";
import { localISODate } from "@/lib/format";
import { LOAN_KIND_LABELS } from "@/lib/house";
import { useSaved } from "@/lib/query-keys";

/** The loan being refinanced; its terms pre-fill the replacement. */
export interface ReplacingLoan {
  loan: LoanResponse;
  record: LoanRecordResponse | undefined;
}

function loanTitle(replacing: ReplacingLoan | null) {
  return replacing ? "Replace at refinance" : "Record a loan";
}

function LoanForm({
  replacing,
  onClose,
}: {
  replacing: ReplacingLoan | null;
  onClose: () => void;
}) {
  const today = localISODate();
  const loan = replacing?.loan;
  const record = replacing?.record;

  const [name, setName] = useState("");
  const [lender, setLender] = useState(loan?.lender ?? "");
  const [kind, setKind] = useState<LoanKind>(loan?.kind ?? "amortizing");
  const [principal, setPrincipal] = useState(loan ? String(loan.balance) : "");
  const [rate, setRate] = useState(loan ? String(loan.rate_percent) : "");
  const [payment, setPayment] = useState(loan ? String(loan.payment) : "");
  const [term, setTerm] = useState(
    record?.term_months != null ? String(record.term_months) : "",
  );
  const [firstDue, setFirstDue] = useState(loan?.next_due ?? "");
  const [statementBalance, setStatementBalance] = useState(
    loan ? String(loan.balance) : "",
  );
  const [statementDate, setStatementDate] = useState(loan ? today : "");
  const [notes, setNotes] = useState(record?.notes ?? "");
  const [closedOn, setClosedOn] = useState(today);

  const saved = useSaved("house", onClose);
  const create = useCreateLoan(saved);
  const replace = useReplaceLoan(saved);
  const mutation = replacing ? replace : create;

  const canSubmit =
    name.trim() !== "" &&
    lender.trim() !== "" &&
    Number(principal) > 0 &&
    principal.trim() !== "" &&
    rate.trim() !== "" &&
    Number(rate) >= 0 &&
    Number(payment) > 0 &&
    firstDue !== "" &&
    statementBalance.trim() !== "" &&
    Number(statementBalance) >= 0 &&
    statementDate !== "" &&
    (!replacing || closedOn !== "");

  function save() {
    const terms = {
      name: name.trim(),
      lender: lender.trim(),
      kind,
      principal: Number(principal),
      annual_rate: Number(rate),
      payment: Number(payment),
      term_months: term.trim() === "" ? null : Number(term),
      first_due_on: firstDue,
      statement_balance: Number(statementBalance),
      statement_balance_as_of: statementDate,
      notes: notes.trim(),
    };
    if (replacing) {
      replace.mutate({
        loanId: replacing.loan.id,
        data: { ...terms, closed_on: closedOn },
      });
    } else {
      create.mutate({ data: terms });
    }
  }

  return (
    <DialogForm
      onSubmit={save}
      canSave={canSubmit}
      mutation={mutation}
      errorFallback="Failed to save the loan"
      submitLabel={loanTitle(replacing)}
      onCancel={onClose}
    >
      {replacing && (
        <TextField
          label="Old loan closes on"
          type="date"
          value={closedOn}
          onChange={setClosedOn}
        />
      )}
      <FieldGroup>
        <TextField
          label="Name"
          value={name}
          placeholder={replacing ? "New loan name" : undefined}
          onChange={setName}
        />
        <TextField label="Lender" value={lender} onChange={setLender} />
      </FieldGroup>
      <Select
        label="Kind"
        value={kind}
        onChange={(v) => setKind(v as LoanKind)}
      >
        <LabelOptions labels={LOAN_KIND_LABELS} />
      </Select>
      <FieldGroup>
        <TextField
          label="Principal"
          type="number"
          min={0.01}
          step="0.01"
          value={principal}
          onChange={setPrincipal}
        />
        <TextField
          label="Annual rate (%)"
          type="number"
          min={0}
          step="0.001"
          value={rate}
          onChange={setRate}
        />
        <TextField
          label="Payment"
          type="number"
          min={0.01}
          step="0.01"
          value={payment}
          onChange={setPayment}
        />
        <TextField
          label="Term (months, optional)"
          type="number"
          min={1}
          step="1"
          value={term}
          onChange={setTerm}
        />
      </FieldGroup>
      <TextField
        label="First due date"
        type="date"
        value={firstDue}
        onChange={setFirstDue}
      />
      <FieldGroup>
        <TextField
          label="Statement balance"
          type="number"
          min={0}
          step="0.01"
          value={statementBalance}
          onChange={setStatementBalance}
        />
        <TextField
          label="Statement date"
          type="date"
          value={statementDate}
          onChange={setStatementDate}
        />
      </FieldGroup>
      <TextField label="Notes" value={notes} onChange={setNotes} multiline />
    </DialogForm>
  );
}

/** Dialog to record a loan, or to replace one at a refinance. */
export function LoanDialog({
  open,
  replacing = null,
  onClose,
}: {
  open: boolean;
  replacing?: ReplacingLoan | null;
  onClose: () => void;
}) {
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={loanTitle(replacing)}
      subtitle={
        replacing
          ? `Enter the new loan's terms. It needs its own name and payment tag; ${replacing.loan.name} closes on the date below.`
          : "A loan on the house, with its latest statement."
      }
    >
      <LoanForm replacing={replacing} onClose={onClose} />
    </Dialog>
  );
}
