import { useState } from "react";
import {
  useFindObligationPaymentCandidates,
  useMarkObligationPaid,
} from "@/api/generated/house/house";
import type { ObligationResponse } from "@/api/generated/model";
import { Dialog, DialogForm } from "@/components/Dialog";
import { Loaded } from "@/components/Page";
import { RadioCards } from "@/components/RadioCards";
import { formatCurrency, formatDate } from "@/lib/format";
import { useSaved } from "@/lib/query-keys";

function MarkPaidForm({
  obligation,
  onClose,
}: {
  obligation: ObligationResponse;
  onClose: () => void;
}) {
  const [picked, setPicked] = useState<string | null>(null);
  const candidatesQuery = useFindObligationPaymentCandidates(obligation.id);
  const mutation = useMarkObligationPaid(useSaved("house", onClose));

  return (
    <DialogForm
      onSubmit={() =>
        picked !== null &&
        mutation.mutate({
          obligationId: obligation.id,
          data: { transaction_id: picked },
        })
      }
      canSave={picked !== null}
      mutation={mutation}
      errorFallback="Failed to mark paid"
      submitLabel="Mark paid"
      onCancel={onClose}
    >
      <Loaded
        query={candidatesQuery}
        label="Finding rows..."
        inline
        errorFallback="Failed to find matching rows"
      >
        {(candidates) =>
          candidates.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              No matching rows found. Check that the payment was uploaded.
            </p>
          ) : (
            <RadioCards
              legend="Matching rows"
              hideLegend
              options={candidates.map((c) => ({
                value: c.id,
                label: c.merchant,
                detail: formatCurrency(Math.abs(c.amount)),
                description: `${formatDate(c.date)} · ${c.account_name}`,
              }))}
              value={picked}
              onChange={setPicked}
            />
          )
        }
      </Loaded>
    </DialogForm>
  );
}

/** Dialog that links the row that paid an obligation. */
export function MarkPaidDialog({
  obligation,
  onClose,
}: {
  obligation: ObligationResponse | null;
  onClose: () => void;
}) {
  return (
    <Dialog
      open={obligation !== null}
      onClose={onClose}
      title="Mark paid"
      subtitle={
        obligation &&
        `Pick the row that paid ${obligation.name}, due ${formatDate(obligation.due)}.`
      }
    >
      {obligation && <MarkPaidForm obligation={obligation} onClose={onClose} />}
    </Dialog>
  );
}
