import { Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import {
  useDeleteManualEntry,
  useListManualEntries,
} from "@/api/generated/house/house";
import type { ManualEntryResponse } from "@/api/generated/model";
import { Button } from "@/components/Button";
import { ConfirmDialog } from "@/components/Dialog";
import { ManualCreditDialog } from "@/components/house/ManualCreditDialog";
import { IconButton } from "@/components/IconButton";
import { Loaded } from "@/components/Page";
import { Pill } from "@/components/Pill";
import { Section, SectionEmpty, SectionList } from "@/components/Section";
import { dotted, formatCurrency, formatDate } from "@/lib/format";
import { type Owner, SHARE_KIND_LABELS } from "@/lib/house";
import { useSaved } from "@/lib/query-keys";

function splitText(entry: ManualEntryResponse, owners: Owner[]): string {
  return owners
    .map((o) => {
      const pct = entry.owner_shares?.[o.id];
      return `${o.name} ${pct == null ? "—" : `${pct}%`}`;
    })
    .join(", ");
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
    <ConfirmDialog
      open={entry !== null}
      onClose={onClose}
      title="Delete credit"
      confirmLabel="Delete credit"
      tone="destructive"
      mutation={mutation}
      errorFallback="Failed to delete credit"
      onConfirm={() => entry && mutation.mutate({ transactionId: entry.id })}
    >
      {entry &&
        `${entry.description}, ${formatCurrency(entry.amount)}. It leaves the shares.`}
    </ConfirmDialog>
  );
}

/** Credits entered by hand (closing through escrow, an early premium), each with a delete action. */
export function ManualCreditsSection({ owners }: { owners: Owner[] }) {
  const query = useListManualEntries();
  const [recording, setRecording] = useState(false);
  const [deleting, setDeleting] = useState<ManualEntryResponse | null>(null);
  return (
    <Section
      id="house-credits"
      title="Recorded credits"
      description="Contributions that passed through no imported account."
      action={
        <Button
          variant="secondary"
          icon={<Plus className="size-4" />}
          onClick={() => setRecording(true)}
        >
          Record a credit
        </Button>
      }
    >
      <Loaded query={query} label="Loading credits..." inline>
        {(entries) =>
          entries.length === 0 ? (
            <SectionEmpty>No credits recorded by hand yet.</SectionEmpty>
          ) : (
            <SectionList>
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
                      {dotted(
                        splitText(entry, owners),
                        entry.account_name,
                        entry.document_ref,
                      )}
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
                      onClick={() => setDeleting(entry)}
                    />
                  </div>
                </li>
              ))}
            </SectionList>
          )
        }
      </Loaded>
      <ManualCreditDialog
        open={recording}
        owners={owners}
        onClose={() => setRecording(false)}
      />
      <DeleteConfirm entry={deleting} onClose={() => setDeleting(null)} />
    </Section>
  );
}
