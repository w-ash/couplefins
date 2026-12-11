import { useState } from "react";
import {
  useGetCoOwnedAsset,
  useSaveCoOwnedAsset,
} from "@/api/generated/house/house";
import type {
  ContributionKind,
  CoOwnedAssetResponse,
} from "@/api/generated/model";
import { Button } from "@/components/Button";
import { FieldGroup, FormError, TextField } from "@/components/form";
import { InlineSuccess } from "@/components/InlineSuccess";
import { Loaded } from "@/components/Page";
import { CONTRIBUTION_KIND_LABELS } from "@/lib/house";
import { useInvalidate } from "@/lib/query-keys";

const ALL_KINDS = Object.keys(CONTRIBUTION_KIND_LABELS) as ContributionKind[];

function AssetForm({ asset }: { asset: CoOwnedAssetResponse | null }) {
  const invalidate = useInvalidate("house");
  const [name, setName] = useState(asset?.name ?? "");
  const [threshold, setThreshold] = useState(
    String(asset?.repair_threshold ?? 0),
  );
  const [kinds, setKinds] = useState<ContributionKind[]>(
    asset?.qualifying_kinds ?? ALL_KINDS,
  );
  const [balance, setBalance] = useState(
    asset?.bank_balance != null ? String(asset.bank_balance) : "",
  );
  const [balanceDate, setBalanceDate] = useState(
    asset?.bank_balance_as_of ?? "",
  );
  const [saved, setSaved] = useState(false);

  const mutation = useSaveCoOwnedAsset({
    mutation: {
      onSuccess: () => {
        setSaved(true);
        invalidate();
      },
    },
  });

  const thresholdValue = Number(threshold);
  const thresholdValid = threshold.trim() !== "" && thresholdValue >= 0;
  const balanceValid =
    balance.trim() === "" || Number.isFinite(Number(balance));
  const canSave = name.trim() !== "" && thresholdValid && balanceValid;

  function toggleKind(kind: ContributionKind) {
    setSaved(false);
    setKinds((prev) =>
      prev.includes(kind) ? prev.filter((k) => k !== kind) : [...prev, kind],
    );
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!canSave) return;
    setSaved(false);
    const hasBalance = balance.trim() !== "";
    mutation.mutate({
      data: {
        name: name.trim(),
        repair_threshold: thresholdValue,
        qualifying_kinds: ALL_KINDS.filter((k) => kinds.includes(k)),
        bank_balance: hasBalance ? Number(balance) : null,
        bank_balance_as_of: hasBalance && balanceDate ? balanceDate : null,
      },
    });
  }

  const edit = (set: (v: string) => void) => (v: string) => {
    setSaved(false);
    set(v);
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      {!asset && (
        <p className="text-sm text-muted-foreground">
          Set up the home once; both of you can edit it.
        </p>
      )}
      <TextField label="Name" value={name} onChange={edit(setName)} />
      <TextField
        label="Repair threshold"
        type="number"
        min={0}
        step="any"
        value={threshold}
        onChange={edit(setThreshold)}
      />
      <fieldset className="space-y-2">
        <legend className="text-sm font-medium text-foreground">
          Qualifying contributions
        </legend>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          {ALL_KINDS.map((kind) => (
            <label
              key={kind}
              className="flex items-center gap-2 text-sm text-foreground"
            >
              <input
                type="checkbox"
                checked={kinds.includes(kind)}
                onChange={() => toggleKind(kind)}
              />
              {CONTRIBUTION_KIND_LABELS[kind]}
            </label>
          ))}
        </div>
      </fieldset>
      <FieldGroup>
        <TextField
          label="Bank balance"
          type="number"
          step="any"
          value={balance}
          onChange={edit(setBalance)}
        />
        <TextField
          label="Bank balance date"
          hint={balance.trim() === "" && "Enter a balance to set its date."}
          type="date"
          disabled={balance.trim() === ""}
          value={balanceDate}
          onChange={edit(setBalanceDate)}
        />
      </FieldGroup>
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" disabled={!canSave} loading={mutation.isPending}>
          Save house
        </Button>
        {saved && <InlineSuccess>House saved</InlineSuccess>}
        <FormError error={mutation.error} fallback="Failed to save the house" />
      </div>
    </form>
  );
}

export function CoOwnedAssetEditor() {
  // A null asset is a saved answer: no asset yet.
  return (
    <Loaded
      query={useGetCoOwnedAsset()}
      label="Loading the house..."
      errorFallback="Failed to load the house."
    >
      {(asset) => <AssetForm key={asset?.id ?? "new"} asset={asset} />}
    </Loaded>
  );
}
