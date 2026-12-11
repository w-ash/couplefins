import { Link2 } from "lucide-react";
import { useState } from "react";
import type {
  LedgerMonthResponse,
  LedgerYearResponse,
  MonthReference,
  SettleUpDataResponse,
} from "@/api/generated/model";
import { useRecordSettlement } from "@/api/generated/settlements/settlements";
import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { FormError } from "@/components/form";
import { CandidateChecklist } from "@/components/settle/CandidateChecklist";
import type { People } from "@/components/settle/people";
import { cn } from "@/lib/cn";
import { formatCurrency, formatMonthYear, parseDate } from "@/lib/format";
import {
  computeSettlementAmount,
  deriveSettlementDirection,
  ledgerMonthKey,
  type SelectedCandidate,
} from "@/lib/ledger";
import { useSaved } from "@/lib/query-keys";

function CoveredMonthsPicker({
  options,
  selectedKeys,
  onToggle,
}: {
  // The selected year's months, oldest first.
  options: LedgerMonthResponse[];
  selectedKeys: string[];
  onToggle: (key: string) => void;
}) {
  if (options.length === 0) return null;
  return (
    <div className="space-y-1.5">
      <p className="text-xs font-medium text-muted-foreground">
        Covers — pick every month this payment settles
      </p>
      <div className="flex flex-wrap gap-1.5">
        {options.map((m) => {
          const key = ledgerMonthKey(m);
          const isSelected = selectedKeys.includes(key);
          return (
            <button
              key={key}
              type="button"
              aria-pressed={isSelected}
              onClick={() => onToggle(key)}
              className={cn(
                "rounded-full border px-3 py-1 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                isSelected
                  ? "border-primary/40 bg-primary/10 text-primary"
                  : "border-border text-muted-foreground hover:bg-muted hover:text-foreground",
              )}
            >
              {formatMonthYear(m.year, m.month)}
            </button>
          );
        })}
      </div>
    </div>
  );
}

/** Finds the bank transfers that paid the year's balance and records them as a settlement. */
export function LinkSettlement({
  data,
  yearRow,
  monthsForYear,
  drilledMonth,
  people,
  onLinked,
}: {
  data: SettleUpDataResponse;
  yearRow: LedgerYearResponse | null;
  monthsForYear: LedgerMonthResponse[];
  /** The month the reader is drilled into: the default coverage (US-SETTLE-8). */
  drilledMonth: MonthReference;
  people: People;
  /** Called with the success message once a settlement is recorded. */
  onLinked: (message: string) => void;
}) {
  // Scoped to the selected year, so the amount searched for is the one the
  // hero shows.
  const direction = yearRow?.balance ?? null;
  const options = [...monthsForYear].sort((a, b) => a.month - b.month);

  const [selected, setSelected] = useState<SelectedCandidate[]>([]);
  // Null until the reader picks, so the default follows the drilled month.
  const [pickedKeys, setPickedKeys] = useState<string[] | null>(null);
  const drilledKey = ledgerMonthKey(drilledMonth);
  const coveredKeys =
    pickedKeys ??
    (options.some((m) => ledgerMonthKey(m) === drilledKey) ? [drilledKey] : []);

  const mutation = useRecordSettlement(
    useSaved("settlements", () => setSelected([])),
  );

  // Nothing to record when the year holds no balance.
  if (!direction) return null;

  // Who paid whom is read from the legs: the balance says what is owed, not
  // what happened.
  const derived = deriveSettlementDirection(selected, data.persons);
  const amount = computeSettlementAmount(selected);
  const coveredMonths: MonthReference[] = options
    .filter((m) => coveredKeys.includes(ledgerMonthKey(m)))
    .map((m) => ({ year: m.year, month: m.month }));
  const monthNames = coveredMonths
    .map((m) => formatMonthYear(m.year, m.month))
    .join(", ");

  const record = () => {
    if (!derived) return;
    // Paid the day the newest leg landed, at local midnight.
    const paidOn = selected.map((c) => c.date).sort()[selected.length - 1];
    mutation.mutate(
      {
        data: {
          amount,
          ...derived,
          method: selected[0].merchant,
          settled_at: parseDate(paidOn).toISOString(),
          linked_transaction_ids: selected.map((c) => c.id),
          covered_months: coveredMonths,
        },
      },
      {
        onSuccess: () =>
          onLinked(
            `Settlement linked — ${people.getPersonName(derived.from_person_id)} paid ${people.getPersonName(derived.to_person_id)} ${formatCurrency(amount)} for ${monthNames}`,
          ),
      },
    );
  };

  return (
    <Card className="space-y-4">
      <CandidateChecklist
        amount={direction.amount}
        initialSearchMonth={null}
        searchFloor={yearRow?.span?.start ?? null}
        persons={data.persons}
        selectedIds={selected.map((c) => c.id)}
        onSelectionChange={(_ids, candidates) => setSelected(candidates)}
        latestTransactionMonth={data.latest_transaction_month}
        defaultExpanded={false}
      />
      {selected.length > 0 && (
        <>
          <CoveredMonthsPicker
            options={options}
            selectedKeys={coveredKeys}
            onToggle={(key) =>
              setPickedKeys(
                coveredKeys.includes(key)
                  ? coveredKeys.filter((k) => k !== key)
                  : [...coveredKeys, key],
              )
            }
          />
          <Button
            icon={<Link2 className="size-4" />}
            onClick={record}
            disabled={coveredMonths.length === 0 || derived === null}
            loading={mutation.isPending}
            loadingText="Linking..."
          >
            {coveredMonths.length > 0
              ? `Mark as settlement for ${monthNames} (${formatCurrency(amount)})`
              : "Pick the months it covers"}
          </Button>
        </>
      )}
      <FormError error={mutation.error} fallback="Failed to link settlement" />
    </Card>
  );
}
