import { useState } from "react";
import type {
  TransactionResponse,
  UpdateTransactionRequest,
} from "@/api/generated/model";
import { useUpdateTransaction } from "@/api/generated/transactions/transactions";
import { Button } from "@/components/Button";
import { Combobox } from "@/components/Combobox";
import { Field, FormError } from "@/components/form";
import { InlineError } from "@/components/InlineError";
import {
  OwnerSharesEditor,
  useOwnerShares,
} from "@/components/OwnerSharesEditor";
import { PercentInput } from "@/components/PercentInput";
import { SegmentedControl } from "@/components/SegmentedControl";
import { DepositorSelect } from "@/components/transactions/DepositorSelect";
import { TransactionEditHistory } from "@/components/transactions/TransactionEditHistory";
import type { TransactionLookups } from "@/components/transactions/useTransactionLookups";
import { cn } from "@/lib/cn";
import {
  computeShares,
  formatCurrency,
  formatDate,
  parsePercent,
} from "@/lib/format";
import { baseInputClass, inputErrorClass } from "@/lib/input-styles";
import { useSaved } from "@/lib/query-keys";
import { DISCUSS_TAG, hasDiscussTag } from "@/lib/transaction-filters";

const SCOPE_OPTIONS = [
  { value: "household", label: "Household" },
  { value: "personal", label: "Personal" },
] as const;

function sameList(a: readonly string[], b: readonly string[]): boolean {
  return a.length === b.length && a.every((v, i) => v === b[i]);
}

/** An amount the ledger keeps as typed: at most two decimals. */
const DOLLARS_AND_CENTS = /^-?(\d+(\.\d{0,2})?|\.\d{1,2})$/;

/**
 * One row's fields as a form. It saves only the fields that changed; a row flagged
 * for discussion also offers to save with the flag removed.
 */
export function TransactionEditor({
  tx,
  lookups,
  onSaved,
  onCancel,
}: {
  tx: TransactionResponse;
  lookups: TransactionLookups;
  onSaved: () => void;
  onCancel: () => void;
}) {
  const { persons, personNames } = lookups;
  const [date, setDate] = useState(tx.date);
  const [amount, setAmount] = useState(String(tx.amount));
  const [category, setCategory] = useState(tx.category);
  const [tags, setTags] = useState<string[]>(tx.tags);
  const [notes, setNotes] = useState(tx.notes);
  const [split, setSplit] = useState(String(tx.payer_percentage));
  const [household, setHousehold] = useState(tx.household);
  const [isExcluded, setIsExcluded] = useState(tx.is_excluded);
  const [depositor, setDepositor] = useState(tx.depositor_person_id ?? "");
  const ownerShares = useOwnerShares(
    persons,
    persons[0] ? (tx.shares[persons[0].id] ?? 50) : 50,
  );
  const mutation = useUpdateTransaction(useSaved("transactions", onSaved));
  const saving = mutation.isPending;
  const isJoint = tx.is_joint;

  const parsedAmount = Number.parseFloat(amount);
  const parsedSplit = parsePercent(split);
  const amountHasError = amount !== "" && !DOLLARS_AND_CENTS.test(amount);
  const splitHasError = !isJoint && split !== "" && parsedSplit === null;
  const ownerSharesInvalid = isJoint && ownerShares.invalid;

  const fields: UpdateTransactionRequest = {};
  if (date !== tx.date) fields.date = date;
  if (!Number.isNaN(parsedAmount) && parsedAmount !== tx.amount)
    fields.amount = parsedAmount;
  if (category !== tx.category) fields.category = category;
  if (!sameList(tags, tx.tags)) fields.tags = tags;
  if (notes !== tx.notes) fields.notes = notes;
  if (household !== tx.household) fields.household = household;
  if (isExcluded !== tx.is_excluded) fields.is_excluded = isExcluded;
  if (isJoint) {
    // null resets the shares to 50/50.
    if (ownerShares.reset) {
      if (tx.owner_shares !== null) fields.owner_shares = null;
    } else if (ownerShares.edited) fields.owner_shares = ownerShares.payload;
    if (depositor !== (tx.depositor_person_id ?? ""))
      fields.depositor_person_id = depositor || null;
  } else if (parsedSplit !== null && parsedSplit !== tx.payer_percentage) {
    fields.payer_percentage = parsedSplit;
  }
  const canSave =
    Object.keys(fields).length > 0 &&
    !amountHasError &&
    !splitHasError &&
    !ownerSharesInvalid;

  const payerName = personNames.get(tx.payer_person_id ?? "") ?? "Unknown";
  const otherName =
    persons.find((p) => p.id !== tx.payer_person_id)?.name ?? "Other";
  const shares =
    parsedSplit !== null && !Number.isNaN(parsedAmount)
      ? computeShares(Math.abs(parsedAmount), parsedSplit)
      : null;

  function save(data: UpdateTransactionRequest) {
    mutation.mutate({ transactionId: tx.id, data });
  }

  return (
    <form
      className="py-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (canSave && !saving) save(fields);
      }}
      onKeyDown={(e) => {
        if (e.key === "Escape") onCancel();
      }}
    >
      {!isJoint && !tx.is_advance && (
        <div className="mb-3 flex items-center gap-2 text-sm text-muted-foreground">
          <span className="w-16 shrink-0">Scope</span>
          <SegmentedControl
            options={[...SCOPE_OPTIONS]}
            value={household ? "household" : "personal"}
            onChange={(v) => setHousehold(v === "household")}
            size="sm"
            shape="pill"
          />
        </div>
      )}

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 sm:gap-x-6 sm:gap-y-3">
        <Field
          inline
          label="Date"
          hint={
            tx.original_date && `originally ${formatDate(tx.original_date)}`
          }
        >
          <input
            type="date"
            value={date}
            onChange={(e) => setDate(e.target.value)}
            className={cn(baseInputClass, "w-40")}
            disabled={saving}
          />
        </Field>

        <div>
          <Field
            inline
            label="Amount"
            hint={
              tx.original_amount != null &&
              `originally ${formatCurrency(tx.original_amount)}`
            }
          >
            <input
              type="number"
              inputMode="decimal"
              step="0.01"
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              className={cn(
                baseInputClass,
                "w-28 tabular-nums",
                amountHasError && inputErrorClass,
              )}
              disabled={saving}
              aria-invalid={amountHasError || undefined}
            />
          </Field>
          {amountHasError && (
            <div className="mt-1 pl-18">
              <InlineError>Enter dollars and cents, like -42.25</InlineError>
            </div>
          )}
        </div>

        <Field inline label="Category">
          <Combobox
            mode="single"
            options={lookups.categoryOptions}
            value={category}
            onChange={(v) => setCategory(v as string)}
            disabled={saving}
            className="flex-1"
          />
        </Field>

        <div className="flex items-start gap-2 text-sm text-muted-foreground">
          <label htmlFor="tx-tags" className="mt-2 w-16 shrink-0">
            Tags
          </label>
          <Combobox
            id="tx-tags"
            mode="multi"
            options={lookups.tagOptions}
            value={tags}
            onChange={(v) => setTags(v as string[])}
            placeholder="shared, s50"
            disabled={saving}
            className="min-w-48 flex-1"
          />
        </div>
      </div>

      <div className="mt-3">
        <Field inline label="Notes">
          <textarea
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            rows={2}
            className={cn(baseInputClass, "flex-1 resize-y")}
            disabled={saving}
          />
        </Field>
      </div>

      {isJoint ? (
        <div className="mt-3 space-y-3">
          {ownerShares.pair && (
            <OwnerSharesEditor
              owners={ownerShares.pair}
              values={ownerShares.values}
              absAmount={
                Number.isNaN(parsedAmount) ? 0 : Math.abs(parsedAmount)
              }
              disabled={saving}
              isDefault={tx.owner_shares === null && !ownerShares.edited}
              onChange={ownerShares.onChange}
              onReset={ownerShares.onReset}
            />
          )}
          {ownerSharesInvalid && (
            <InlineError>Shares must be 0–100</InlineError>
          )}
          {tx.amount > 0 && (
            <DepositorSelect
              owners={persons}
              value={depositor}
              onChange={setDepositor}
              disabled={saving}
            />
          )}
        </div>
      ) : tx.is_advance ? (
        <p className="mt-3 text-sm text-muted-foreground">
          The joint account pays for this, so it has no split. To split it,
          remove the joint tag and save first.
        </p>
      ) : (
        <div className="mt-3 flex items-center gap-2 text-sm text-muted-foreground">
          <label htmlFor="tx-split" className="w-16 shrink-0">
            Split
          </label>
          <PercentInput
            id="tx-split"
            value={split}
            onChange={setSplit}
            disabled={saving}
            error={splitHasError}
          />
          <div aria-live="polite" className="tabular-nums">
            {shares &&
              `${payerName}: ${formatCurrency(shares.payerShare)} · ${otherName}: ${formatCurrency(shares.otherShare)}`}
          </div>
        </div>
      )}

      <div className="mt-3 flex flex-wrap items-center gap-4">
        <label
          className="flex items-center gap-2 text-sm text-muted-foreground"
          title="Excluded transactions don't count toward settlement or budget"
        >
          <input
            type="checkbox"
            checked={isExcluded}
            onChange={(e) => setIsExcluded(e.target.checked)}
            disabled={saving}
            className="size-4 accent-primary"
          />
          Exclude
        </label>

        <div className="flex w-full flex-wrap gap-2 sm:ml-auto sm:w-auto">
          <Button
            variant="secondary"
            size="sm"
            onClick={onCancel}
            disabled={saving}
          >
            Cancel
          </Button>
          {hasDiscussTag(tx) && (
            <Button
              variant="secondary"
              size="sm"
              onClick={() =>
                save({
                  ...fields,
                  tags: tags.filter((t) => t.toLowerCase() !== DISCUSS_TAG),
                })
              }
              disabled={saving}
            >
              Mark discussed
            </Button>
          )}
          <Button
            type="submit"
            size="sm"
            disabled={!canSave}
            loading={saving}
            loadingText="Saving"
          >
            Save Changes
          </Button>
        </div>
      </div>
      <FormError error={mutation.error} fallback="Could not save this row." />

      <TransactionEditHistory transactionId={tx.id} personNames={personNames} />
    </form>
  );
}
