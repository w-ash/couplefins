import { ArrowLeft, Check } from "lucide-react";
import type { PreviewUploadResponse } from "@/api/generated/model";
import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { ProgressBar } from "@/components/ProgressBar";
import { UnmappedCategoriesWarning } from "@/components/UnmappedCategoriesWarning";
import { AdjustmentSkippedNote } from "@/components/upload/UploadPreviewCards";
import { cn } from "@/lib/cn";

/** The preview's counts beside its rows, with Confirm Import and Back. */
export function UploadActionPanel({
  reviewing,
  preview,
  acceptedCount,
  onToggleAll,
  onConfirm,
  onBack,
  isUploading,
  progress,
}: {
  /** True on the review step, where changed rows are accepted or rejected. */
  reviewing: boolean;
  preview: PreviewUploadResponse;
  acceptedCount: number;
  onToggleAll: (accept: boolean) => void;
  onConfirm: () => void;
  onBack: () => void;
  isUploading: boolean;
  progress: { current: number; total: number; detail: string } | null;
}) {
  const changedCount = reviewing ? preview.changed_transactions.length : 0;
  const counts = [
    {
      label: "New",
      value: preview.new_transactions.length,
      tone: "text-foreground",
    },
    { label: "Changed", value: changedCount, tone: "text-accent-foreground" },
    {
      label: "Unchanged",
      value: preview.unchanged_count,
      tone: "text-muted-foreground",
    },
    {
      label: "Removed",
      value: preview.removed_transactions.length,
      tone: "text-negative",
    },
  ].filter((c) => c.value > 0);

  return (
    <Card
      as="aside"
      padding="compact"
      className="space-y-4 md:sticky md:top-6 md:self-start"
    >
      <dl className="grid grid-cols-2 gap-y-2 text-sm">
        {counts.map((c) => (
          <div key={c.label} className="contents">
            <dt className="text-muted-foreground">{c.label}</dt>
            <dd className={cn("text-right font-medium tabular-nums", c.tone)}>
              {c.value}
            </dd>
          </div>
        ))}
      </dl>

      <AdjustmentSkippedNote count={preview.skipped_adjustment_count} />
      <UnmappedCategoriesWarning
        categories={preview.unmapped_categories}
        compact
      />

      {changedCount > 0 && (
        <>
          <div className="flex gap-2">
            <Button
              variant="secondary"
              size="sm"
              onClick={() => onToggleAll(true)}
            >
              Accept All
            </Button>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => onToggleAll(false)}
            >
              Reject All
            </Button>
          </div>
          <p className="text-sm text-muted-foreground">
            {acceptedCount} of {changedCount} accepted
          </p>
        </>
      )}

      <div className="space-y-2 border-t border-border pt-4">
        <Button
          onClick={onConfirm}
          loading={isUploading}
          loadingText="Importing…"
          icon={<Check className="size-4" />}
          fullWidth
        >
          Confirm Import
        </Button>
        {isUploading && progress && (
          <div className="space-y-1.5">
            <ProgressBar pct={(progress.current / progress.total) * 100} />
            <p className="text-center text-xs text-muted-foreground">
              {progress.detail}
            </p>
          </div>
        )}
        <Button
          variant="secondary"
          onClick={onBack}
          disabled={isUploading}
          icon={<ArrowLeft className="size-4" />}
          fullWidth
        >
          Back
        </Button>
      </div>
    </Card>
  );
}
