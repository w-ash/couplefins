import { ArrowRight, HandCoins, ListChecks, Plus, Upload } from "lucide-react";
import { Link } from "react-router";
import type {
  PreviewUploadResponse,
  UploadHistoryEntryResponse,
  UploadSummaryResponse,
} from "@/api/generated/model";
import { Banner } from "@/components/Banner";
import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { UnmappedCategoriesWarning } from "@/components/UnmappedCategoriesWarning";
import { AnimatedCheck } from "@/components/upload/AnimatedCheck";
import { typeBreakdown } from "@/components/upload/UploadPreviewCards";
import { cn } from "@/lib/cn";
import { dotted, formatMonthYear, plural } from "@/lib/format";
import { buildTransactionsUrl } from "@/lib/transaction-links";

// Static classes, since Tailwind cannot see `grid-cols-${n}`.
const GRID_COLS: Record<number, string> = {
  3: "grid-cols-3",
  4: "grid-cols-4",
};

const nextStepClass =
  "flex w-full items-center gap-2.5 rounded-lg px-3 py-2.5 text-left text-sm text-foreground transition-colors hover:bg-muted/50";

/** The month a file covers, from its first new, changed, or removed row. */
function uploadMonth(
  preview: PreviewUploadResponse,
): { year: number; month: number } | null {
  const date =
    preview.new_transactions[0]?.date ??
    preview.changed_transactions[0]?.incoming.date ??
    preview.removed_transactions[0]?.date;
  if (!date) return null;
  const [year, month] = date.split("-").map(Number);
  return { year, month };
}

/** What the import did, its warnings, and where to go next. */
export function UploadConfirmedCard({
  summary,
  preview,
  partner,
  history,
  onReset,
}: {
  summary: UploadSummaryResponse;
  preview: PreviewUploadResponse;
  partner: { id: string; name: string } | undefined;
  history: UploadHistoryEntryResponse[];
  onReset: () => void;
}) {
  const month = uploadMonth(preview);
  const partnerPending =
    partner !== undefined &&
    month !== null &&
    !history.some((e) => {
      if (e.person_id !== partner.id || !e.date_range_start) return false;
      const [y, m] = e.date_range_start.split("-").map(Number);
      return y === month.year && m === month.month;
    });

  const stats = [
    { label: "New", value: summary.new_count, tone: "text-foreground" },
    {
      label: "Updated",
      value: summary.updated_count,
      tone: "text-accent-foreground",
    },
    {
      label: "Unchanged",
      value: summary.skipped_count,
      tone: "text-muted-foreground",
    },
    ...(summary.removed_count > 0
      ? [
          {
            label: "Removed",
            value: summary.removed_count,
            tone: "text-negative",
          },
        ]
      : []),
  ];

  return (
    <Card aria-live="polite" className="step-enter mt-6">
      <div className="flex items-center gap-3">
        <AnimatedCheck />
        <div>
          <h2 className="font-medium text-lg text-foreground">
            Upload Complete
          </h2>
          {month && (
            <p className="text-sm text-muted-foreground">
              {dotted(
                formatMonthYear(month.year, month.month, "long"),
                typeBreakdown(preview.new_transactions),
              )}
            </p>
          )}
        </div>
      </div>

      <dl className={cn("mt-5 grid gap-4 text-sm", GRID_COLS[stats.length])}>
        {stats.map((stat) => (
          <div key={stat.label} className="flex flex-col-reverse text-center">
            <dt className="text-muted-foreground">{stat.label}</dt>
            <dd className={cn("text-lg font-semibold tabular-nums", stat.tone)}>
              {stat.value}
            </dd>
          </div>
        ))}
      </dl>

      {summary.warnings.length > 0 && (
        <Banner
          tone="warning"
          role="alert"
          className="mt-4"
          title={plural("warning", summary.warnings.length)}
        >
          <ul className="list-disc pl-4">
            {summary.warnings.map((warning, i) => (
              // biome-ignore lint/suspicious/noArrayIndexKey: static result rows, never reordered; warnings can repeat verbatim
              <li key={i}>{warning}</li>
            ))}
          </ul>
        </Banner>
      )}

      <UnmappedCategoriesWarning
        categories={summary.unmapped_categories}
        className="mt-4"
      />

      {month && (
        <div className="mt-5 space-y-1 border-t border-border pt-5">
          <p className="mb-2 text-xs font-medium uppercase tracking-wide text-muted-foreground">
            Next steps
          </p>
          <Link
            to={buildTransactionsUrl({ range: month })}
            className={nextStepClass}
          >
            <ListChecks className="size-4 text-muted-foreground" />
            <span className="flex-1">Review transactions</span>
            <ArrowRight className="size-4 text-muted-foreground" />
          </Link>
          {partnerPending ? (
            <button type="button" onClick={onReset} className={nextStepClass}>
              <Upload className="size-4 text-muted-foreground" />
              <span className="flex-1">Upload {partner.name}'s CSV</span>
              <ArrowRight className="size-4 text-muted-foreground" />
            </button>
          ) : (
            <Link
              to={`/settle?year=${month.year}&month=${month.month}`}
              className={nextStepClass}
            >
              <HandCoins className="size-4 text-muted-foreground" />
              <span className="flex-1">Settle up</span>
              <ArrowRight className="size-4 text-muted-foreground" />
            </Link>
          )}
        </div>
      )}

      <Button
        variant="secondary"
        onClick={onReset}
        icon={<Plus className="size-4" />}
        fullWidth
        className="mt-5"
      >
        Upload Another CSV
      </Button>
    </Card>
  );
}
