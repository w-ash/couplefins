import { ArrowLeft, ChevronRight, Pencil } from "lucide-react";
import { useMemo, useState } from "react";
import type { BulkUpdateRequest, TagAction } from "@/api/generated/model";
import {
  useBulkModifyTags,
  useBulkUpdateTransactions,
} from "@/api/generated/transactions/transactions";
import { Button } from "@/components/Button";
import { Combobox, type ComboboxOption } from "@/components/Combobox";
import { Field, FormError } from "@/components/form";
import {
  OwnerSharesEditor,
  useOwnerShares,
} from "@/components/OwnerSharesEditor";
import { PercentInput } from "@/components/PercentInput";
import { SegmentedControl } from "@/components/SegmentedControl";
import {
  DepositorSelect,
  KEEP_DEPOSITOR,
} from "@/components/transactions/DepositorSelect";
import type { TransactionLookups } from "@/components/transactions/useTransactionLookups";
import { parsePercent, plural } from "@/lib/format";
import { useSaved } from "@/lib/query-keys";

const TAG_ACTIONS = [
  { value: "add", label: "Add" },
  { value: "remove", label: "Remove" },
] as const;

type UpdateFields = Omit<BulkUpdateRequest, "transaction_ids">;

/** A change to apply: the field it names in the result, and its line in the review. */
interface Change {
  field: string;
  line: string;
}

/**
 * Edits the selected rows together: pick the changes, review them, apply them. It
 * reports the result line through `onDone`.
 */
export function BulkEditToolbar({
  selectedIds,
  totalCount,
  selectedTagCounts,
  allJoint,
  lookups,
  onDone,
  onCancel,
}: {
  selectedIds: Set<string>;
  totalCount: number;
  selectedTagCounts: Map<string, number>;
  /** True when every selected row is joint; owner-share and depositor edits need it. */
  allJoint: boolean;
  lookups: TransactionLookups;
  onDone: (message: string) => void;
  onCancel: () => void;
}) {
  const { persons, categoryOptions } = lookups;
  const [reviewing, setReviewing] = useState(false);
  const [splitValue, setSplitValue] = useState("");
  const [category, setCategory] = useState("");
  const [tagAction, setTagAction] = useState<TagAction>("add");
  const [selectedTags, setSelectedTags] = useState<string[]>([]);
  const [depositor, setDepositor] = useState(KEEP_DEPOSITOR);
  const ownerShares = useOwnerShares(persons, null);
  const saved = useSaved("transactions");
  const updateMutation = useBulkUpdateTransactions(saved);
  const tagsMutation = useBulkModifyTags(saved);
  const saving = updateMutation.isPending || tagsMutation.isPending;
  const count = selectedIds.size;

  const split = allJoint ? null : parsePercent(splitValue);
  const splitHasError = !allJoint && splitValue !== "" && split === null;
  const ownerSharesHaveError = allJoint && ownerShares.invalid;

  const update: UpdateFields = {};
  const changes: Change[] = [];
  const { pair, reset, firstShare } = ownerShares;
  if (allJoint && pair && (reset || firstShare !== null)) {
    update.owner_shares = ownerShares.payload;
    changes.push({
      field: "owner shares",
      line: reset
        ? "Reset owner shares to 50/50"
        : `Set owner shares to ${pair[0].name} ${firstShare}% / ${pair[1].name} ${100 - (firstShare ?? 0)}%`,
    });
  }
  if (allJoint && depositor !== KEEP_DEPOSITOR) {
    update.depositor_person_id = depositor || null;
    changes.push({
      field: "depositor",
      line: depositor
        ? `Set depositor to ${persons.find((p) => p.id === depositor)?.name ?? "—"}`
        : "Mark deposits unassigned",
    });
  }
  if (split !== null) {
    update.payer_percentage = split;
    changes.push({ field: "split", line: `Set split to ${split}%` });
  }
  if (category) {
    update.category = category;
    changes.push({
      field: "category",
      line: `Change category to ${categoryOptions.find((o) => o.value === category)?.label ?? category}`,
    });
  }
  if (selectedTags.length > 0) {
    changes.push({
      field: "tags",
      line: `${tagAction === "add" ? "Add" : "Remove"} tags: ${selectedTags.join(", ")}`,
    });
  }
  const canReview =
    changes.length > 0 && !splitHasError && !ownerSharesHaveError && count > 0;

  const tagOptions = useMemo((): ComboboxOption[] => {
    if (tagAction === "remove") {
      return [...selectedTagCounts.entries()]
        .sort(([a], [b]) => a.localeCompare(b))
        .map(([tag, tagCount]) => ({
          value: tag,
          label: tagCount < count ? `${tag} (${tagCount}/${count})` : tag,
        }));
    }
    return lookups.tags.map((tag) => {
      const tagCount = selectedTagCounts.get(tag) ?? 0;
      if (tagCount === count) return { value: tag, label: `${tag} (all)` };
      if (tagCount > 0)
        return { value: tag, label: `${tag} — on ${tagCount} of ${count}` };
      return { value: tag, label: tag };
    });
  }, [tagAction, lookups.tags, selectedTagCounts, count]);

  async function apply() {
    const transaction_ids = [...selectedIds];
    const saveTags = async () => {
      if (selectedTags.length > 0)
        await tagsMutation.mutateAsync({
          data: { transaction_ids, action: tagAction, tags: selectedTags },
        });
    };
    const saveFields = async () => {
      if (Object.keys(update).length > 0)
        await updateMutation.mutateAsync({
          data: { transaction_ids, ...update },
        });
    };
    try {
      // The server refuses a split on a row tagged joint, so a removed tag
      // goes before the split and an added one after it.
      if (tagAction === "remove") {
        await saveTags();
        await saveFields();
      } else {
        await saveFields();
        await saveTags();
      }
    } catch {
      return; // The mutation's error shows below.
    }
    onDone(
      `Updated ${changes.map((c) => c.field).join(", ")} on ${plural("transaction", transaction_ids.length)}`,
    );
  }

  return (
    <div
      role="toolbar"
      aria-label="Bulk edit"
      className="space-y-3 rounded-lg border border-border bg-card px-4 py-3 shadow-sm"
      onKeyDown={(e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          if (!reviewing) setReviewing(canReview);
          else if (!saving) void apply();
        } else if (e.key === "Escape") {
          if (reviewing) setReviewing(false);
          else onCancel();
        }
      }}
    >
      <div className="flex items-center gap-3">
        <span className="flex items-center gap-1.5 text-sm font-medium text-foreground">
          <Pencil className="size-3.5 text-primary" />
          {count} of {totalCount} selected
        </span>
        <Button
          variant="secondary"
          size="sm"
          onClick={onCancel}
          disabled={saving}
          className="ml-auto"
        >
          Cancel
        </Button>
      </div>

      {reviewing ? (
        <>
          <div aria-live="polite">
            <p className="mb-2 text-sm font-medium text-foreground">
              Apply to {plural("transaction", count)}:
            </p>
            <ul className="list-disc space-y-1 pl-5 text-sm text-foreground marker:text-primary">
              {changes.map((c) => (
                <li key={c.field}>{c.line}</li>
              ))}
            </ul>
          </div>
          <FormError
            error={updateMutation.error ?? tagsMutation.error}
            fallback="Could not apply these changes."
          />
          <div className="flex justify-end gap-2">
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setReviewing(false)}
              disabled={saving}
              icon={<ArrowLeft className="size-3.5" />}
            >
              Back
            </Button>
            <Button
              size="sm"
              onClick={() => void apply()}
              loading={saving}
              loadingText="Applying"
            >
              Apply Changes
            </Button>
          </div>
        </>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 sm:gap-x-6 sm:gap-y-3">
            {!allJoint && (
              <Field inline label="Split">
                <PercentInput
                  value={splitValue}
                  onChange={setSplitValue}
                  placeholder="—"
                  error={splitHasError}
                />
              </Field>
            )}
            <Field inline label="Category">
              <Combobox
                mode="single"
                options={categoryOptions}
                value={category}
                onChange={(v) => setCategory(v as string)}
                placeholder="No change"
                allowCreate={false}
                className="flex-1"
              />
            </Field>
            {allJoint && pair && (
              <div className="sm:col-span-2">
                <OwnerSharesEditor
                  owners={pair}
                  values={ownerShares.values}
                  isDefault={false}
                  onChange={ownerShares.onChange}
                  onReset={ownerShares.onReset}
                />
              </div>
            )}
            {allJoint && (
              <DepositorSelect
                owners={persons}
                value={depositor}
                onChange={setDepositor}
                allowKeep
              />
            )}
            <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground sm:col-span-2">
              <span className="w-16 shrink-0">Tags</span>
              <SegmentedControl
                options={[...TAG_ACTIONS]}
                value={tagAction}
                onChange={(action) => {
                  setTagAction(action);
                  setSelectedTags([]);
                }}
                shape="pill"
              />
              <Combobox
                mode="multi"
                options={tagOptions}
                value={selectedTags}
                onChange={(v) => setSelectedTags(v as string[])}
                placeholder="No change"
                allowCreate={tagAction === "add"}
                className="min-w-48 flex-1"
              />
            </div>
          </div>
          <div className="flex justify-end">
            <Button
              size="sm"
              onClick={() => setReviewing(true)}
              disabled={!canReview}
              icon={<ChevronRight className="size-3.5" />}
            >
              Review Changes
            </Button>
          </div>
        </>
      )}
    </div>
  );
}
