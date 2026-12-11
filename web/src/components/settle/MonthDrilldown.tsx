import { Download } from "lucide-react";
import { useState } from "react";
import type { SettleUpDataResponse } from "@/api/generated/model";
import {
  useFinalizePeriod,
  useUnfinalizePeriod,
} from "@/api/generated/reconciliation/reconciliation";
import { Button } from "@/components/Button";
import { FormError } from "@/components/form";
import { InlineLoading } from "@/components/PageStates";
import { AdjustmentExportDialog } from "@/components/settle/AdjustmentExportDialog";
import { FinalizationBanner } from "@/components/settle/FinalizationBanner";
import type { People } from "@/components/settle/people";
import { SettleUpAuditTable } from "@/components/settle/SettleUpAuditTable";
import { UploadStatusRow } from "@/components/UploadStatusRow";
import { MONTHS } from "@/lib/format";
import { useSaved } from "@/lib/query-keys";

/**
 * One month's audit, upload status, lock and export. It takes a plain year and
 * month, so it also serves a month with no ledger row: that month still needs
 * its lock and export (US-CLOSE-1/2).
 */
export function MonthDrilldown({
  year,
  month,
  data,
  people,
}: {
  year: number;
  month: number;
  data: SettleUpDataResponse;
  people: People;
}) {
  const [exportOpen, setExportOpen] = useState(false);
  const saved = useSaved("settlements");
  const finalize = useFinalizePeriod(saved);
  const unfinalize = useUnfinalizePeriod(saved);

  // Month-scoped fields lag one fetch behind while the month loads
  // (keepPreviousData), so another month's numbers never show here.
  if (data.year !== year || data.month !== month) {
    return <InlineLoading label={`Loading ${MONTHS[month - 1]}...`} />;
  }

  return (
    <>
      <UploadStatusRow
        statuses={data.upload_statuses}
        getPersonColor={people.getPersonColor}
      />
      <SettleUpAuditTable data={data} personNames={people.personNames} />
      <FinalizationBanner
        isFinalized={data.is_finalized}
        finalizedAt={data.finalized_at}
        onFinalize={() => finalize.mutate({ data: { year, month, notes: "" } })}
        onUnfinalize={() => unfinalize.mutate({ data: { year, month } })}
        isPending={finalize.isPending || unfinalize.isPending}
        warnings={data.finalization_warnings}
      />
      <FormError
        error={finalize.error ?? unfinalize.error}
        fallback="Failed to change the month's lock"
      />
      <Button
        variant="quiet"
        className="min-h-11 sm:min-h-0"
        icon={<Download className="size-3.5" />}
        onClick={() => setExportOpen(true)}
      >
        Export adjustments to Monarch
      </Button>
      <AdjustmentExportDialog
        open={exportOpen}
        onClose={() => setExportOpen(false)}
        year={year}
        month={month}
      />
    </>
  );
}
