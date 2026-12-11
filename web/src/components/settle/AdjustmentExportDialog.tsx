import { ArrowDownLeft, ArrowUpRight, Download } from "lucide-react";
import { useCallback, useState } from "react";
import { Link } from "react-router";
import { errorText } from "@/api/client";
import type { AdjustmentResponse } from "@/api/generated/model";
import {
  useGetPersons,
  usePreviewAdjustments,
} from "@/api/generated/persons/persons";
import { Button } from "@/components/Button";
import { Dialog, DialogActions } from "@/components/Dialog";
import { InlineError } from "@/components/InlineError";
import { InlineSuccess } from "@/components/InlineSuccess";
import { Loaded } from "@/components/Page";
import { useTemporary } from "@/hooks/useTemporary";
import { downloadAdjustmentCsv } from "@/lib/adjustments";
import { cn } from "@/lib/cn";
import {
  formatCurrency,
  formatDate,
  formatMonthYear,
  plural,
} from "@/lib/format";
import { useIdentityStore } from "@/lib/identity";
import {
  amountCellClass,
  amountHeaderCellClass,
  cellClass,
  headerCellClass,
  tableHeaderRowClass,
} from "@/lib/layout";

function AdjustmentRow({ adj }: { adj: AdjustmentResponse }) {
  const isCredit = adj.amount >= 0;
  return (
    <tr className="border-b border-border-muted">
      <td className={cn(cellClass, "text-muted-foreground tabular-nums")}>
        {formatDate(adj.date)}
      </td>
      <td className={cn(cellClass, "text-foreground")}>{adj.merchant}</td>
      <td
        className={cn(cellClass, "hidden text-muted-foreground sm:table-cell")}
      >
        {adj.category}
      </td>
      <td
        className={cn(
          amountCellClass,
          isCredit ? "text-positive" : "text-negative",
        )}
      >
        <span className="inline-flex items-center gap-1">
          {isCredit ? (
            <ArrowUpRight className="size-3.5" />
          ) : (
            <ArrowDownLeft className="size-3.5" />
          )}
          {formatCurrency(adj.amount)}
        </span>
      </td>
    </tr>
  );
}

export function AdjustmentExportDialog({
  open,
  onClose,
  year,
  month,
}: {
  open: boolean;
  onClose: () => void;
  year: number;
  month: number;
}) {
  const personId = useIdentityStore((s) => s.currentPersonId);

  const { data: persons } = useGetPersons();
  const person = persons?.find((p) => p.id === personId);

  const previewQuery = usePreviewAdjustments(personId ?? "", year, month, {
    query: { enabled: open && personId != null },
  });
  const preview = previewQuery.data;

  const [isDownloading, setIsDownloading] = useState(false);
  const [successMessage, setSuccessMessage] = useTemporary<string | null>(null);
  const [downloadError, setDownloadError] = useState<string | null>(null);

  const hasAccount = (person?.adjustment_account ?? "").trim() !== "";
  const monthLabel = formatMonthYear(year, month, "long");

  const handleDownload = useCallback(async () => {
    if (!personId) return;
    setIsDownloading(true);
    setDownloadError(null);
    try {
      const { rowCount } = await downloadAdjustmentCsv(personId, year, month);
      setSuccessMessage(`Downloaded ${plural("row", rowCount)}`);
    } catch (err) {
      setDownloadError(errorText(err, "Download failed"));
    } finally {
      setIsDownloading(false);
    }
  }, [personId, year, month, setSuccessMessage]);

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="Export Adjustments"
      subtitle={monthLabel}
    >
      {!hasAccount && (
        <div className="rounded-lg border border-border bg-muted/30 p-4 text-sm text-muted-foreground">
          <p>
            Set up your adjustment account in{" "}
            <Link
              to="/settings"
              onClick={onClose}
              className="font-medium text-primary underline underline-offset-2"
            >
              Settings
            </Link>{" "}
            to enable export.
          </p>
        </div>
      )}

      {hasAccount && (
        <Loaded
          query={previewQuery}
          label="Loading adjustments..."
          errorFallback="Failed to load preview"
        >
          {(preview) =>
            preview.adjustments.length === 0 ? (
              <p className="py-6 text-center text-sm text-muted-foreground">
                No adjustments for {monthLabel}.
              </p>
            ) : (
              <>
                <p className="mb-3 text-sm text-muted-foreground">
                  {plural("adjustment", preview.adjustment_count)} for your
                  Monarch account
                </p>
                <div className="max-h-64 overflow-auto rounded-lg border border-border px-3">
                  <table className="w-full text-sm">
                    <thead className="sticky top-0 bg-card">
                      <tr className={tableHeaderRowClass}>
                        <th className={headerCellClass}>Date</th>
                        <th className={headerCellClass}>Merchant</th>
                        <th
                          className={cn(
                            headerCellClass,
                            "hidden sm:table-cell",
                          )}
                        >
                          Category
                        </th>
                        <th className={amountHeaderCellClass}>Amount</th>
                      </tr>
                    </thead>
                    <tbody>
                      {preview.adjustments.map((adj) => (
                        <AdjustmentRow key={adj.dedup_id} adj={adj} />
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )
          }
        </Loaded>
      )}

      {downloadError && (
        <div className="mt-3">
          <InlineError>{downloadError}</InlineError>
        </div>
      )}

      <DialogActions>
        {successMessage && <InlineSuccess>{successMessage}</InlineSuccess>}
        <Button variant="secondary" size="sm" onClick={onClose}>
          Close
        </Button>
        {hasAccount && preview && preview.adjustments.length > 0 && (
          <Button
            size="sm"
            disabled={isDownloading}
            loading={isDownloading}
            loadingText="Downloading"
            icon={<Download className="size-4" />}
            onClick={handleDownload}
          >
            Download CSV
          </Button>
        )}
      </DialogActions>
    </Dialog>
  );
}
