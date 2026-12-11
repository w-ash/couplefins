import { ChevronLeft, ChevronRight } from "lucide-react";
import { useState } from "react";
import { IconButton } from "@/components/IconButton";
import { cn } from "@/lib/cn";
import type { DateRange } from "@/lib/date-range";
import { isSingleMonth, monthStartEnd } from "@/lib/date-range";
import { currentMonth, currentYear, SHORT_MONTHS } from "@/lib/format";

interface MonthGridProps {
  startDate: string;
  endDate: string;
  onSelect: (range: DateRange) => void;
  initialYear: number;
}

export function MonthGrid({
  startDate,
  endDate,
  onSelect,
  initialYear,
}: MonthGridProps) {
  const [year, setYear] = useState(initialYear);
  const selected = isSingleMonth(startDate, endDate);
  const thisYear = currentYear();
  const thisMonth = currentMonth();

  return (
    <div className="flex min-w-64 flex-col gap-3">
      <div className="flex items-center justify-center gap-6">
        <IconButton
          label="Previous year"
          icon={ChevronLeft}
          onClick={() => setYear((y) => y - 1)}
        />
        <span className="text-sm font-medium text-popover-foreground">
          {year}
        </span>
        <IconButton
          label="Next year"
          icon={ChevronRight}
          onClick={() => setYear((y) => y + 1)}
        />
      </div>

      <div className="grid grid-cols-4 gap-2">
        {SHORT_MONTHS.map((label, i) => {
          const month = i + 1;
          const isSelected =
            selected !== null &&
            selected.year === year &&
            selected.month === month;
          const isCurrentMonth = year === thisYear && month === thisMonth;

          return (
            <button
              key={label}
              type="button"
              onClick={() => onSelect(monthStartEnd(year, month))}
              className={cn(
                "rounded-lg py-2.5 text-center text-sm transition-colors",
                isSelected
                  ? "bg-primary font-medium text-primary-foreground"
                  : "text-popover-foreground hover:bg-accent",
                isCurrentMonth && !isSelected && "font-bold",
              )}
            >
              {label}
            </button>
          );
        })}
      </div>
    </div>
  );
}
