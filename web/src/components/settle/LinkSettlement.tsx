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
import { InlineSuccess } from "@/components/InlineSuccess";
import { CandidateChecklist } from "@/components/settle/CandidateChecklist";
import type { People } from "@/components/settle/people";
import { useTemporary } from "@/hooks/useTemporary";
import { cn } from "@/lib/cn";
import { formatCurrency, formatMonthYear } from "@/lib/format";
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
  defaultMonth,
  people,
}: {
  data: SettleUpDataResponse;
  yearRow: LedgerYearResponse | null;
  monthsForYear: LedgerMonthResponse[];
  // The month the reader is drilled into — the 1:1 default coverage.
  defaultMonth: MonthReference;
  people: People;
}) {
  // Scoped to the selected year, so the amount searched for is the one the
  // hero shows.
  const direction = yearRow?.balance ?? null;

  const options = [...monthsForYear].sort((a, b) => a.month - b.month);
  // Default one portion at the currently viewed month; fall back to the
  // oldest month still carrying a balance.
  const defaultOption =
    options.find(
      (m) => m.year === defaultMonth.year && m.month === defaultMonth.month,
    ) ??
    options.find((m) => m.balance !== null) ??
    options[0];

  const [selected, setSelected] = useState<SelectedCandidate[]>([]);
  const [coveredKeys, setCoveredKeys] = useState<string[]>(
    defaultOption ? [ledgerMonthKey(defaultOption)] : [],
  );
  const [successMessage, setSuccessMessage] = useTemporary<string | null>(
    null,
    4000,
  );

  // Who actually paid whom, read from the selected legs — the
  // outstanding-balance direction is what is owed, not what happened.
  const derived = deriveSettlementDirection(selected, data.persons);
  const amount = computeSettlementAmount(selected);

  const mutation = useRecordSettlement(
    useSaved("settlements", () => {
      if (derived) {
        setSuccessMessage(
          `Settlement linked — ${people.getPersonName(derived.from_person_id)} paid ${people.getPersonName(derived.to_person_id)} ${formatCurrency(amount)}`,
        );
      }
      setSelected([]);
    }),
  );

  // Nothing to record when the year holds no balance.
  if (!direction) return null;

  const selectedIds = selected.map((c) => c.id);
  const coveredMonths: MonthReference[] = options
    .filter((m) => coveredKeys.includes(ledgerMonthKey(m)))
    .map((m) => ({ year: m.year, month: m.month }));

  return (
    <Card>
      <CandidateChecklist
        amount={direction.amount}
        initialSearchMonth={null}
        searchFloor={yearRow?.span?.start ?? null}
        persons={data.persons}
        selectedIds={selectedIds}
        onSelectionChange={(_ids, candidates) => setSelected(candidates)}
        latestTransactionMonth={data.latest_transaction_month}
        defaultExpanded={false}
      />
      {selected.length > 0 && (
        <div className="mt-4 space-y-4">
          <CoveredMonthsPicker
            options={options}
            selectedKeys={coveredKeys}
            onToggle={(key) =>
              setCoveredKeys((prev) =>
                prev.includes(key)
                  ? prev.filter((k) => k !== key)
                  : [...prev, key],
              )
            }
          />
          <Button
            icon={<Link2 className="size-4" />}
            onClick={() => {
              if (!derived) return;
              mutation.mutate({
                data: {
                  amount,
                  ...derived,
                  method: selected[0].merchant,
                  linked_transaction_ids: selectedIds,
                  // The backend settles each of these months and stores
                  // the resulting portions.
                  covered_months: coveredMonths,
                },
              });
            }}
            disabled={coveredMonths.length === 0 || derived === null}
            loading={mutation.isPending}
            loadingText="Linking..."
          >
            Mark as settlement ({formatCurrency(amount)})
          </Button>
        </div>
      )}
      {successMessage && (
        <div className="mt-3">
          <InlineSuccess>{successMessage}</InlineSuccess>
        </div>
      )}
      <div className="mt-3 empty:hidden">
        <FormError
          error={mutation.error}
          fallback="Failed to link settlement"
        />
      </div>
    </Card>
  );
}
