import { Calendar } from "lucide-react";
import { useMemo } from "react";
import { MonthGrid } from "@/components/MonthGrid";
import { ResponsivePopover } from "@/components/ResponsivePopover";
import { cn } from "@/lib/cn";
import { isSingleMonth, monthStartEnd } from "@/lib/date-range";
import {
  currentMonth,
  currentYear,
  formatMonthYear,
  useSetMonthParams,
} from "@/lib/format";
import { triggerButtonClass } from "@/lib/input-styles";

/**
 * The month is always the caller's to supply — the page that owns the period
 * resolves it. Null means it is not known yet: the trigger stays mounted but
 * inert rather than showing today's date.
 */
export function MonthPicker({
  value,
}: {
  value: { year: number; month: number } | null;
}) {
  const setMonth = useSetMonthParams();

  const pending = value === null;
  // Today only anchors the (unreachable) grid while pending — the label says
  // "Loading month" rather than showing it.
  const { year, month } = value ?? {
    year: currentYear(),
    month: currentMonth(),
  };
  const label = pending
    ? "Loading month"
    : formatMonthYear(year, month, "long");

  const { startDate, endDate } = useMemo(
    () => monthStartEnd(year, month),
    [year, month],
  );

  return (
    <ResponsivePopover
      trigger={
        <>
          <Calendar className="size-4 text-muted-foreground" />
          {label}
        </>
      }
      triggerLabel="Select month"
      triggerClassName={cn(
        triggerButtonClass,
        "disabled:cursor-default disabled:text-muted-foreground",
      )}
      disabled={pending}
      align="end"
      popoverClassName="p-4"
      title="Choose month"
    >
      {(close) => (
        <MonthGrid
          startDate={startDate}
          endDate={endDate}
          onSelect={(range) => {
            const selected = isSingleMonth(range.startDate, range.endDate);
            if (selected) setMonth(selected);
            close();
          }}
          initialYear={year}
        />
      )}
    </ResponsivePopover>
  );
}
