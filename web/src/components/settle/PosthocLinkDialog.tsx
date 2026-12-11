import { useMutation } from "@tanstack/react-query";
import { Link2, X } from "lucide-react";
import { useState } from "react";
import type {
  LedgerSettlementResponse,
  LinkedTransactionResponse,
  MonthReference,
} from "@/api/generated/model";
import {
  markTransactionAsSettlement,
  useUnlinkSettlementTransaction,
} from "@/api/generated/settlements/settlements";
import { Button } from "@/components/Button";
import { Dialog, DialogActions } from "@/components/Dialog";
import { FormError } from "@/components/form";
import { IconButton } from "@/components/IconButton";
import { CandidateChecklist } from "@/components/settle/CandidateChecklist";
import { type People, Person } from "@/components/settle/people";
import { formatCurrency, plural } from "@/lib/format";
import { attributedMonth } from "@/lib/ledger";
import { useInvalidate, useSaved } from "@/lib/query-keys";

function LinkedRow({
  tx,
  settlementId,
  people,
}: {
  tx: LinkedTransactionResponse;
  settlementId: string;
  people: People;
}) {
  const unlinkMutation = useUnlinkSettlementTransaction(
    useSaved("settlements"),
  );

  return (
    <li className="flex flex-wrap items-center gap-2 rounded-md bg-muted/30 px-3 py-1.5 text-sm">
      <Person people={people} id={tx.payer_person_id ?? ""} />
      <span className="min-w-0 truncate text-foreground">{tx.merchant}</span>
      <span className="ml-auto shrink-0 tabular-nums text-foreground">
        {formatCurrency(tx.amount)}
      </span>
      <IconButton
        label={`Unlink ${tx.merchant}`}
        icon={X}
        tone="destructive"
        pending={unlinkMutation.isPending}
        onClick={() =>
          unlinkMutation.mutate({
            settlementId,
            transactionId: tx.id,
          })
        }
      />
      <FormError
        error={unlinkMutation.error}
        fallback="Failed to unlink transaction"
      />
    </li>
  );
}

/** Links bank transfers to a recorded settlement, or unlinks them. */
export function PosthocLinkDialog({
  onClose,
  settlement,
  persons,
  people,
  latestTransactionMonth,
}: {
  onClose: () => void;
  settlement: LedgerSettlementResponse;
  persons: Array<{ id: string; name: string }>;
  people: People;
  latestTransactionMonth: MonthReference | null;
}) {
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const invalidate = useInvalidate("settlements");
  const link = useMutation({
    mutationFn: (ids: string[]) =>
      Promise.all(
        ids.map((transaction_id) =>
          markTransactionAsSettlement({
            transaction_id,
            settlement_id: settlement.id,
            is_settlement: true,
          }),
        ),
      ),
    onSuccess: () => {
      setSelectedIds([]);
      invalidate();
    },
  });

  const linked = settlement.linked_transactions ?? [];

  return (
    <Dialog
      open
      onClose={onClose}
      title="Link bank transactions"
      subtitle={
        <>
          <p className="flex flex-wrap items-center gap-1.5">
            <Person people={people} id={settlement.from_person_id} />
            <span>paid</span>
            <Person people={people} id={settlement.to_person_id} />
            <span className="tabular-nums">
              {formatCurrency(settlement.amount)}
            </span>
          </p>
          <p className="mt-2 text-xs text-muted-foreground/70">
            Linked transactions are excluded from spending totals.
          </p>
        </>
      }
    >
      <div className="space-y-4">
        {linked.length > 0 && (
          <div>
            <p className="mb-2 text-xs font-medium text-muted-foreground">
              Already linked
            </p>
            <ul className="space-y-1.5">
              {linked.map((tx) => (
                <LinkedRow
                  key={tx.id}
                  tx={tx}
                  settlementId={settlement.id}
                  people={people}
                />
              ))}
            </ul>
          </div>
        )}
        <CandidateChecklist
          amount={settlement.amount}
          // Start the search where the payment's oldest recorded portion
          // points — the month it actually settles.
          initialSearchMonth={attributedMonth(settlement)}
          searchFloor={null}
          persons={persons}
          selectedIds={selectedIds}
          onSelectionChange={(picked) =>
            setSelectedIds(picked.map((c) => c.id))
          }
          latestTransactionMonth={latestTransactionMonth}
        />
        <FormError error={link.error} fallback="Failed to link transactions" />
      </div>

      <DialogActions>
        <Button variant="secondary" size="sm" onClick={onClose}>
          Close
        </Button>
        {selectedIds.length > 0 && (
          <Button
            size="sm"
            onClick={() => link.mutate(selectedIds)}
            loading={link.isPending}
            loadingText="Linking..."
            icon={<Link2 className="size-4" />}
          >
            Link {plural("transaction", selectedIds.length)}
          </Button>
        )}
      </DialogActions>
    </Dialog>
  );
}
