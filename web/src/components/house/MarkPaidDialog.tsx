import { useState } from "react";
import { errorMessage } from "@/api/client";
import {
  useFindObligationPaymentCandidates,
  useMarkObligationPaid,
} from "@/api/generated/house/house";
import type { ObligationResponse } from "@/api/generated/model";
import { Button } from "@/components/Button";
import { Dialog, DialogFooter, DialogHeader } from "@/components/Dialog";
import { InlineError } from "@/components/InlineError";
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
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (picked === null || mutation.isPending) return;
        mutation.mutate({
          obligationId: obligation.id,
          data: { transaction_id: picked },
        });
      }}
      className="flex max-h-[calc(90dvh-3rem)] flex-col"
    >
      <DialogHeader
        title="Mark paid"
        subtitle={`Pick the row that paid ${obligation.name}, due ${formatDate(obligation.due)}.`}
        onClose={onClose}
      />
      <div className="mt-4 min-h-0 flex-1 overflow-y-auto p-1">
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
      </div>
      {mutation.isError && (
        <div className="mt-3">
          <InlineError>
            {errorMessage(mutation.error, "Failed to mark paid")}
          </InlineError>
        </div>
      )}
      <DialogFooter>
        <Button variant="secondary" onClick={onClose}>
          Cancel
        </Button>
        <Button
          type="submit"
          disabled={picked === null}
          loading={mutation.isPending}
        >
          Mark paid
        </Button>
      </DialogFooter>
    </form>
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
    <Dialog open={obligation !== null} onClose={onClose}>
      {obligation && <MarkPaidForm obligation={obligation} onClose={onClose} />}
    </Dialog>
  );
}
