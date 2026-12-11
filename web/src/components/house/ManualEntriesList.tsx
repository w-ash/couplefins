import { Trash2 } from "lucide-react";
import { useState } from "react";
import { errorMessage } from "@/api/client";
import {
  useDeleteManualEntry,
  useListManualEntries,
} from "@/api/generated/house/house";
import type { ManualEntryResponse } from "@/api/generated/model";
import { Button } from "@/components/Button";
import { Dialog, DialogFooter, DialogHeader } from "@/components/Dialog";
import { IconButton } from "@/components/IconButton";
import { InlineError } from "@/components/InlineError";
import { Loaded } from "@/components/Page";
import { Pill } from "@/components/Pill";
import { SectionEmpty } from "@/components/Section";
import { formatCurrency, formatDate } from "@/lib/format";
import { type Owner, SHARE_KIND_LABELS } from "@/lib/house";
import { useSaved } from "@/lib/query-keys";

function splitText(entry: ManualEntryResponse, owners: Owner[]): string {
  return owners
    .map((o, i) => {
      const pct = entry.owner_shares?.[o.id];
      return `${o.name} ${pct == null ? "—" : `${pct}%`}${i < owners.length - 1 ? "," : ""}`;
    })
    .join(" ");
}

function DeleteConfirm({
  entry,
  onClose,
}: {
  entry: ManualEntryResponse | null;
  onClose: () => void;
}) {
  const mutation = useDeleteManualEntry(useSaved("house", onClose));
  return (
    <Dialog open={entry !== null} onClose={onClose} size="sm">
      {entry && (
        <>
          <DialogHeader
            title="Delete credit"
            subtitle={`${entry.description}, ${formatCurrency(entry.amount)}. It leaves the shares.`}
            onClose={onClose}
          />
          {mutation.isError && (
            <div className="mt-3">
              <InlineError>
                {errorMessage(mutation.error, "Failed to delete credit")}
              </InlineError>
            </div>
          )}
          <DialogFooter>
            <Button variant="secondary" onClick={onClose}>
              Cancel
            </Button>
            <Button
              variant="destructive"
              loading={mutation.isPending}
              onClick={() => mutation.mutate({ transactionId: entry.id })}
            >
              Delete credit
            </Button>
          </DialogFooter>
        </>
      )}
    </Dialog>
  );
}

/** Credits recorded by hand, each with a delete action. */
export function ManualEntriesList({ owners }: { owners: Owner[] }) {
  const query = useListManualEntries();
  const [pending, setPending] = useState<ManualEntryResponse | null>(null);

  return (
    <>
      <Loaded query={query} label="Loading credits..." inline>
        {(entries) =>
          entries.length === 0 ? (
            <SectionEmpty>No credits recorded by hand yet.</SectionEmpty>
          ) : (
            <ul className="divide-y divide-border/60">
              {entries.map((entry) => (
                <li
                  key={entry.id}
                  className="flex items-start justify-between gap-3 py-2.5"
                >
                  <div className="min-w-0 space-y-0.5 text-sm">
                    <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
                      <span className="text-muted-foreground tabular-nums">
                        {formatDate(entry.date)}
                      </span>
                      <span className="font-medium text-foreground">
                        {entry.description}
                      </span>
                      {entry.share_kind && (
                        <Pill>{SHARE_KIND_LABELS[entry.share_kind]}</Pill>
                      )}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      {splitText(entry, owners)} · {entry.account_name}
                      {entry.document_ref && ` · ${entry.document_ref}`}
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <span className="text-sm font-medium tabular-nums">
                      {formatCurrency(entry.amount)}
                    </span>
                    <IconButton
                      label={`Delete ${entry.description}`}
                      icon={Trash2}
                      tone="destructive"
                      onClick={() => setPending(entry)}
                    />
                  </div>
                </li>
              ))}
            </ul>
          )
        }
      </Loaded>
      <DeleteConfirm entry={pending} onClose={() => setPending(null)} />
    </>
  );
}
