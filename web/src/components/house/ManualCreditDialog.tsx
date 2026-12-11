import { useState } from "react";
import { useRecordManualEntry } from "@/api/generated/house/house";
import type { ContributionKind } from "@/api/generated/model";
import { Dialog, DialogForm } from "@/components/Dialog";
import { FieldGroup, LabelOptions, Select, TextField } from "@/components/form";
import {
  OwnerSharesEditor,
  useOwnerShares,
} from "@/components/OwnerSharesEditor";
import { localISODate } from "@/lib/format";
import {
  CONTRIBUTION_KIND_LABELS,
  DEFAULT_MANUAL_ACCOUNT,
  type Owner,
} from "@/lib/house";
import { useSaved } from "@/lib/query-keys";

function CreditForm({
  owners,
  onClose,
}: {
  owners: Owner[];
  onClose: () => void;
}) {
  const [accountName, setAccountName] = useState(DEFAULT_MANUAL_ACCOUNT);
  const [date, setDate] = useState(localISODate());
  const [amount, setAmount] = useState("");
  const [kind, setKind] = useState<ContributionKind>("closing");
  const [description, setDescription] = useState("");
  const [documentRef, setDocumentRef] = useState("");
  const shares = useOwnerShares(owners, 50);

  const mutation = useRecordManualEntry(useSaved("house", onClose));

  const amountValue = Number(amount);
  const canSubmit =
    amount.trim() !== "" &&
    amountValue > 0 &&
    date !== "" &&
    description.trim() !== "" &&
    accountName.trim() !== "" &&
    shares.payload != null &&
    !shares.invalid;

  return (
    <DialogForm
      onSubmit={() =>
        shares.payload &&
        mutation.mutate({
          data: {
            account_name: accountName.trim(),
            date,
            amount: amountValue,
            description: description.trim(),
            document_ref: documentRef.trim(),
            share_kind: kind,
            owner_shares: shares.payload,
          },
        })
      }
      canSave={canSubmit}
      mutation={mutation}
      errorFallback="Failed to record the credit"
      submitLabel="Record a credit"
      onCancel={onClose}
    >
      <TextField
        label="Account name"
        value={accountName}
        onChange={setAccountName}
      />
      <FieldGroup>
        <TextField label="Date" type="date" value={date} onChange={setDate} />
        <TextField
          label="Amount"
          type="number"
          min={0}
          step="0.01"
          value={amount}
          onChange={setAmount}
        />
      </FieldGroup>
      <Select
        label="Kind"
        value={kind}
        onChange={(v) => setKind(v as ContributionKind)}
      >
        <LabelOptions labels={CONTRIBUTION_KIND_LABELS} />
      </Select>
      <TextField
        label="Description"
        value={description}
        onChange={setDescription}
      />
      <TextField
        label="Document reference"
        value={documentRef}
        onChange={setDocumentRef}
      />
      {shares.pair && (
        <OwnerSharesEditor
          owners={shares.pair}
          values={shares.values}
          absAmount={amountValue > 0 ? amountValue : undefined}
          isDefault={shares.values[0] === "50" && shares.values[1] === "50"}
          onChange={shares.onChange}
          onReset={shares.onReset}
        />
      )}
    </DialogForm>
  );
}

/** Dialog to record a contribution that passed through no imported account. */
export function ManualCreditDialog({
  open,
  owners,
  onClose,
}: {
  open: boolean;
  owners: Owner[];
  onClose: () => void;
}) {
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="Record a credit"
      subtitle="A contribution that passed through no imported account."
    >
      <CreditForm owners={owners} onClose={onClose} />
    </Dialog>
  );
}
