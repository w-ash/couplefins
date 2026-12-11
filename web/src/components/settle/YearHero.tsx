import { CheckCircle2 } from "lucide-react";
import type { LedgerYearResponse } from "@/api/generated/model";
import { SegmentedControl } from "@/components/SegmentedControl";
import { type People, Person } from "@/components/settle/people";
import { cn } from "@/lib/cn";
import { formatCurrency, formatMonthSpan } from "@/lib/format";
import { heroCardClass } from "@/lib/layout";

/** The selected year's balance, with the year picker above it. */
export function YearHero({
  years,
  yearRow,
  selectedYear,
  onYearChange,
  people,
}: {
  years: number[];
  yearRow: LedgerYearResponse | null;
  selectedYear: number;
  onYearChange: (year: number) => void;
  people: People;
}) {
  const balance = yearRow?.balance ?? null;
  const charged = yearRow?.charged ?? null;
  const paid = yearRow?.paid ?? null;

  return (
    <section
      aria-label="Settlement summary"
      className={cn(heroCardClass, "p-5 sm:p-8")}
    >
      <div className="mb-4 flex justify-center">
        <SegmentedControl
          options={years.map((y) => ({ value: String(y), label: String(y) }))}
          value={String(selectedYear)}
          onChange={(value) => onYearChange(Number(value))}
          size="sm"
          shape="pill"
        />
      </div>

      {balance ? (
        <p className="text-center text-xl font-semibold text-foreground sm:text-2xl">
          <Person people={people} id={balance.from_person_id} size="lg" /> owes{" "}
          <Person people={people} id={balance.to_person_id} size="lg" />{" "}
          <span className="tabular-nums">{formatCurrency(balance.amount)}</span>
        </p>
      ) : (
        <p className="flex items-center justify-center gap-2 text-xl font-semibold text-primary sm:text-2xl">
          <CheckCircle2 className="size-6" />
          {charged
            ? `${selectedYear} is settled`
            : `Nothing to settle in ${selectedYear}`}
        </p>
      )}

      {yearRow?.span && (
        <p className="mt-2 text-center text-sm text-muted-foreground">
          covers {formatMonthSpan(yearRow.span)}
        </p>
      )}
      {/* The working line, so the headline is never a bare number taken on trust. */}
      {paid && (
        <p className="mt-1 text-center text-sm text-muted-foreground tabular-nums">
          {formatCurrency(charged?.amount ?? 0)} charged,{" "}
          {formatCurrency(paid.amount)} paid in {selectedYear}
        </p>
      )}
    </section>
  );
}
