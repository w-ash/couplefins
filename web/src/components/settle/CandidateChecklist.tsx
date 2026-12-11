import { ChevronLeft, ChevronRight, Loader2 } from "lucide-react";
import { useMemo, useState } from "react";
import type {
  MonthReference,
  SettlementCandidateResponse,
} from "@/api/generated/model";
import { useGetSettlementCandidates } from "@/api/generated/settlements/settlements";
import { Button } from "@/components/Button";
import { DisclosureButton } from "@/components/ExpandChevron";
import { IconButton } from "@/components/IconButton";
import { InlineError } from "@/components/InlineError";
import { cn } from "@/lib/cn";
import { stepMonth } from "@/lib/date-range";
import {
  dotted,
  formatCurrency,
  formatDate,
  formatMonthYear,
  formatSignedCurrency,
  plural,
} from "@/lib/format";
import { pairTransfers, type SelectedCandidate } from "@/lib/ledger";
import { usePersonMaps } from "@/lib/persons";

const MAX_LINKED = 2;

function step(m: MonthReference, delta: 1 | -1): MonthReference {
  const [year, month] = stepMonth(m.year, m.month, delta);
  return { year, month };
}

/** One transfer: a sent and received pair, or a single leg. */
function TransferRow({
  legs,
  checked,
  disabled,
  onToggle,
  getPersonName,
}: {
  legs: SettlementCandidateResponse[];
  checked: boolean;
  disabled: boolean;
  onToggle: () => void;
  getPersonName: (id: string) => string;
}) {
  const [first] = legs;
  const sender = legs.find((l) => l.amount < 0);
  const recipient = legs.find((l) => l.amount > 0);
  const name = (leg: SettlementCandidateResponse | undefined) =>
    getPersonName(leg?.payer_person_id ?? "");
  const dates = [...new Set(legs.map((l) => formatDate(l.date)))].join(" – ");
  const reasons = [...new Set(legs.flatMap((l) => l.match_reasons))];

  return (
    <label
      className={cn(
        "flex items-start gap-3 rounded-lg border border-border-muted px-3 py-2.5 transition-colors has-[:checked]:border-primary/40 has-[:checked]:bg-primary/5",
        disabled
          ? "cursor-not-allowed opacity-50"
          : "cursor-pointer hover:bg-muted/40",
      )}
    >
      <input
        type="checkbox"
        checked={checked}
        disabled={disabled}
        onChange={onToggle}
        className="mt-0.5 size-4 shrink-0 accent-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-not-allowed"
      />
      <div className="min-w-0 flex-1">
        <div className="flex items-baseline justify-between gap-2">
          <span className="truncate text-sm font-medium text-foreground">
            {first.merchant}
          </span>
          <span className="shrink-0 text-sm tabular-nums text-foreground">
            {legs.length > 1
              ? formatCurrency(Math.abs(first.amount))
              : formatSignedCurrency(first.amount)}
          </span>
        </div>
        <p className="mt-0.5 text-xs text-muted-foreground">
          {dotted(
            dates,
            legs.length > 1
              ? `${name(sender)} → ${name(recipient)}`
              : name(first),
          )}
        </p>
        {reasons.length > 0 && (
          <p className="mt-1 text-xs text-muted-foreground/70">
            {reasons.join(", ")}
          </p>
        )}
      </div>
    </label>
  );
}

export function CandidateChecklist({
  amount,
  initialSearchMonth,
  searchFloor,
  persons,
  selectedIds,
  onSelectionChange,
  latestTransactionMonth,
}: {
  amount: number;
  // Concrete → the stepper starts on that month (post-hoc linking).
  // null → search the whole outstanding span; the stepper narrows on demand.
  initialSearchMonth: MonthReference | null;
  // Lowest month the stepper can reach — the outstanding span's start at
  // ledger level, the settlement's own month when linking post-hoc.
  searchFloor: MonthReference | null;
  persons: Array<{ id: string; name: string }>;
  selectedIds: string[];
  onSelectionChange: (selected: SelectedCandidate[]) => void;
  latestTransactionMonth: MonthReference | null;
}) {
  const [search, setSearch] = useState<MonthReference | null>(
    initialSearchMonth,
  );

  const {
    data: candidates = [],
    isLoading,
    isError,
  } = useGetSettlementCandidates(
    {
      amount,
      // Omitting the search month lets the backend search the whole
      // outstanding span.
      ...(search
        ? { search_year: search.year, search_month: search.month }
        : {}),
    },
    { query: { enabled: amount > 0, staleTime: 30_000 } },
  );

  const { getPersonName } = usePersonMaps(persons);

  const floor = searchFloor ?? initialSearchMonth;
  const ceiling = latestTransactionMonth;
  const isAtFloor =
    search !== null &&
    (floor === null ||
      (search.year === floor.year && search.month === floor.month));
  const isAtCeiling =
    search !== null &&
    ceiling !== null &&
    search.year === ceiling.year &&
    search.month === ceiling.month;
  // Stepping down from "all months" lands on the newest month in range.
  const narrowTarget = ceiling ?? floor;

  const [showAll, setShowAll] = useState(false);
  const [expanded, setExpanded] = useState(true);
  const goTo = (next: MonthReference | null) => {
    setSearch(next);
    setShowAll(false);
  };

  const { pairs, singles } = useMemo(
    () => pairTransfers(candidates),
    [candidates],
  );
  const visible = showAll ? [...pairs, ...singles] : pairs;

  // One line that says what the collapsed body holds, so the disclosure is
  // worth opening (or safe to leave shut).
  const summary = isLoading
    ? "Searching for matches..."
    : pairs.length > 0
      ? plural("matching transfer", pairs.length)
      : singles.length > 0
        ? `${plural("transfer", singles.length)} found`
        : "No matching transfers found";

  if (amount <= 0) return null;

  return (
    <fieldset className="space-y-3">
      <legend className="text-sm font-medium text-foreground">
        Link bank transactions
      </legend>
      <p className="text-xs text-muted-foreground">
        When you pay via Venmo or Zelle, the transfer shows up as a separate
        transaction. Link it here so it's counted as a settlement, not spending.
      </p>

      <DisclosureButton
        className="min-h-11 sm:min-h-0"
        expanded={expanded}
        onToggle={() => setExpanded(!expanded)}
      >
        {isLoading && <Loader2 className="size-3.5 animate-spin" />}
        {summary}
      </DisclosureButton>

      {isError && (
        <InlineError>Failed to load candidate transactions</InlineError>
      )}

      {expanded && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-1">
            <span className="text-xs text-muted-foreground">Searching:</span>
            <IconButton
              label="Previous month"
              icon={ChevronLeft}
              disabled={search === null ? narrowTarget === null : isAtFloor}
              onClick={() => goTo(search ? step(search, -1) : narrowTarget)}
            />
            <span className="min-w-24 text-center text-xs font-medium text-foreground">
              {search
                ? formatMonthYear(search.year, search.month, "long")
                : "All months"}
            </span>
            <IconButton
              label="Next month"
              icon={ChevronRight}
              // Unbounded when the latest transaction month is unknown: it
              // covers household rows only, so later transfers may still exist.
              disabled={search === null || isAtCeiling}
              onClick={() => search && goTo(step(search, 1))}
            />
            {initialSearchMonth === null && search !== null && (
              <Button
                variant="quiet"
                tone="primary"
                className="min-h-11 sm:min-h-0"
                onClick={() => goTo(null)}
              >
                All months
              </Button>
            )}
          </div>

          {visible.length > 0 && (
            <div className="space-y-2">
              {visible.map((legs) => {
                const ids = legs.map((l) => l.id);
                const checked = ids.every((id) => selectedIds.includes(id));
                return (
                  <TransferRow
                    key={ids.join("+")}
                    legs={legs}
                    checked={checked}
                    disabled={
                      !checked && selectedIds.length + ids.length > MAX_LINKED
                    }
                    onToggle={() => {
                      const next = checked
                        ? selectedIds.filter((id) => !ids.includes(id))
                        : [...selectedIds, ...ids];
                      onSelectionChange(
                        candidates.filter((c) => next.includes(c.id)),
                      );
                    }}
                    getPersonName={getPersonName}
                  />
                );
              })}
            </div>
          )}

          {!showAll && singles.length > 0 && (
            <DisclosureButton
              className="min-h-11 sm:min-h-0"
              expanded={false}
              onToggle={() => setShowAll(true)}
            >
              {pairs.length > 0
                ? `Show ${plural("more transaction", singles.length)}`
                : `Show ${plural("unmatched transaction", singles.length)}`}
            </DisclosureButton>
          )}
        </div>
      )}
    </fieldset>
  );
}
