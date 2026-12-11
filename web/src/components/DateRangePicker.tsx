import { Calendar, ChevronLeft, ChevronRight, Grid3X3 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import type { ChevronProps, DateRange as RdpDateRange } from "react-day-picker";
import { DayPicker } from "react-day-picker";
import { MonthGrid } from "@/components/MonthGrid";
import { ResponsivePopover } from "@/components/ResponsivePopover";
import { SegmentedControl } from "@/components/SegmentedControl";
import { useIsMobile } from "@/hooks/useIsMobile";
import { cn } from "@/lib/cn";
import {
  type DateRange,
  formatRangeLabel,
  lastMonth,
  lastThreeMonths,
  lastYear,
  matchesPreset,
  thisMonth,
  thisYear,
} from "@/lib/date-range";
import { currentYear, localISODate, parseDate } from "@/lib/format";
import { selectInputClass, triggerButtonClass } from "@/lib/input-styles";

const presets: Array<{ label: string; fn: () => DateRange }> = [
  { label: "This Month", fn: thisMonth },
  { label: "Last Month", fn: lastMonth },
  { label: "Last 3 Months", fn: lastThreeMonths },
  { label: "This Year", fn: thisYear },
  { label: "Last Year", fn: lastYear },
];

/** The preset ranges: a sidebar on desktop, a row of chips on phones. */
function Presets({
  startDate,
  endDate,
  onSelect,
  chips,
}: {
  startDate: string;
  endDate: string;
  onSelect: (range: DateRange) => void;
  chips: boolean;
}) {
  return (
    <div
      className={cn(
        "flex",
        chips
          ? "gap-2 overflow-x-auto border-b border-border-muted px-4 py-2"
          : "w-36 flex-col gap-0.5 border-r border-border-muted px-2 py-3",
      )}
    >
      {!chips && (
        <p className="mb-1.5 px-2.5 text-xs font-medium tracking-wider text-muted-foreground/70 uppercase">
          Quick select
        </p>
      )}
      {presets.map((p) => (
        <button
          key={p.label}
          type="button"
          onClick={() => onSelect(p.fn())}
          className={cn(
            "text-sm transition-colors",
            chips
              ? "shrink-0 rounded-full px-3 py-1.5"
              : "rounded-md px-2.5 py-2 text-left",
            matchesPreset(startDate, endDate, p.fn)
              ? "bg-accent font-medium text-accent-foreground"
              : "text-popover-foreground hover:bg-accent hover:text-accent-foreground",
          )}
        >
          {p.label}
        </button>
      ))}
    </div>
  );
}

const CALENDAR_START = new Date(2024, 0);
const CALENDAR_END = new Date(2027, 11);

function CalendarRange({
  months,
  startDate,
  endDate,
  onRangeChange,
}: {
  months: number;
  startDate: string;
  endDate: string;
  onRangeChange: (range: DateRange) => void;
}) {
  const [pendingRange, setPendingRange] = useState<RdpDateRange | undefined>(
    () => ({
      from: parseDate(startDate),
      to: parseDate(endDate),
    }),
  );

  // Sync pending range when external dates change
  useEffect(() => {
    setPendingRange({ from: parseDate(startDate), to: parseDate(endDate) });
  }, [startDate, endDate]);

  const handleSelect = useCallback(
    (range: RdpDateRange | undefined) => {
      setPendingRange(range);
      if (range?.from && range?.to) {
        onRangeChange({
          startDate: localISODate(range.from),
          endDate: localISODate(range.to),
        });
      }
    },
    [onRangeChange],
  );

  return (
    <DayPicker
      mode="range"
      selected={pendingRange}
      onSelect={handleSelect}
      defaultMonth={parseDate(startDate)}
      numberOfMonths={months}
      fixedWeeks
      startMonth={CALENDAR_START}
      endMonth={CALENDAR_END}
      classNames={{
        months: "flex gap-4",
        month: "flex flex-col gap-2",
        month_caption: "flex justify-center items-center h-8",
        caption_label: "text-sm font-medium text-popover-foreground",
        nav: "flex items-center justify-between absolute inset-x-3 top-3",
        button_previous:
          "size-7 inline-flex items-center justify-center rounded-md text-muted-foreground hover:bg-muted transition-colors",
        button_next:
          "size-7 inline-flex items-center justify-center rounded-md text-muted-foreground hover:bg-muted transition-colors",
        weekdays: "flex",
        weekday: "w-9 text-center text-xs font-medium text-muted-foreground/70",
        week: "flex",
        day: "relative size-9 text-center text-sm",
        day_button:
          "relative inline-flex size-9 items-center justify-center rounded-md text-popover-foreground transition-colors hover:bg-accent",
        selected:
          "[&>button]:bg-primary [&>button]:text-primary-foreground [&>button]:rounded-md",
        range_start:
          "[&>button]:bg-primary [&>button]:text-primary-foreground [&>button]:rounded-l-md [&>button]:rounded-r-none",
        range_end:
          "[&>button]:bg-primary [&>button]:text-primary-foreground [&>button]:rounded-r-md [&>button]:rounded-l-none",
        range_middle:
          "[&>button]:bg-primary/15 [&>button]:text-popover-foreground [&>button]:rounded-none",
        today: "[&>button]:font-bold",
        disabled:
          "[&>button]:text-muted-foreground/30 [&>button]:cursor-not-allowed",
        chevron: "size-4",
        root: "relative",
      }}
      components={{
        Chevron: DayPickerChevron,
      }}
    />
  );
}

function DayPickerChevron({ orientation }: ChevronProps) {
  return orientation === "left" ? (
    <ChevronLeft className="size-4" />
  ) : (
    <ChevronRight className="size-4" />
  );
}

const dateInputClass = cn("w-[7.5rem] tabular-nums", selectInputClass);

const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

function isValidDateStr(s: string): boolean {
  if (!DATE_RE.test(s)) return false;
  const d = parseDate(s);
  return localISODate(d) === s;
}

function DateInputFields({
  startDate,
  endDate,
  onRangeChange,
}: {
  startDate: string;
  endDate: string;
  onRangeChange: (range: DateRange) => void;
}) {
  const [start, setStart] = useState(startDate);
  const [end, setEnd] = useState(endDate);

  // Sync when external dates change (e.g. from calendar or preset)
  useEffect(() => {
    setStart(startDate);
    setEnd(endDate);
  }, [startDate, endDate]);

  const commitStart = useCallback(() => {
    if (isValidDateStr(start) && start <= end) {
      onRangeChange({ startDate: start, endDate: end });
    } else {
      setStart(startDate);
    }
  }, [start, end, startDate, onRangeChange]);

  const commitEnd = useCallback(() => {
    if (isValidDateStr(end) && start <= end) {
      onRangeChange({ startDate: start, endDate: end });
    } else {
      setEnd(endDate);
    }
  }, [start, end, endDate, onRangeChange]);

  const handleKeyDown = useCallback(
    (commit: () => void) => (e: React.KeyboardEvent) => {
      if (e.key === "Enter") commit();
    },
    [],
  );

  return (
    <div className="flex items-center gap-2.5">
      <input
        type="text"
        value={start}
        onChange={(e) => setStart(e.target.value)}
        onBlur={commitStart}
        onKeyDown={handleKeyDown(commitStart)}
        placeholder="YYYY-MM-DD"
        className={dateInputClass}
      />
      <span className="text-xs text-muted-foreground/50">to</span>
      <input
        type="text"
        value={end}
        onChange={(e) => setEnd(e.target.value)}
        onBlur={commitEnd}
        onKeyDown={handleKeyDown(commitEnd)}
        placeholder="YYYY-MM-DD"
        className={dateInputClass}
      />
    </div>
  );
}

/** Picks a period by preset, by month, by calendar, or by typed dates. */
export function DateRangePicker({
  startDate,
  endDate,
  setDateRange,
}: {
  startDate: string;
  endDate: string;
  setDateRange: (range: DateRange) => void;
}) {
  const [view, setView] = useState<"months" | "calendar">("months");
  const isMobile = useIsMobile();

  return (
    <ResponsivePopover
      trigger={
        <>
          <Calendar className="size-4 text-muted-foreground" />
          {formatRangeLabel(startDate, endDate)}
        </>
      }
      triggerClassName={cn(triggerButtonClass, "min-h-11")}
      align="end"
      variant="fullscreen"
      title="Choose date range"
      popoverClassName="overflow-hidden"
    >
      {(close) => {
        const apply = (range: DateRange) => {
          setDateRange(range);
          close();
        };
        return (
          <div className={cn("flex", isMobile && "flex-col")}>
            <Presets
              startDate={startDate}
              endDate={endDate}
              onSelect={apply}
              chips={isMobile}
            />
            <div className="flex flex-col gap-3 p-4">
              <SegmentedControl
                options={[
                  {
                    value: "months",
                    label: "Months",
                    icon: <Grid3X3 className="size-3" />,
                  },
                  {
                    value: "calendar",
                    label: "Calendar",
                    icon: <Calendar className="size-3" />,
                  },
                ]}
                value={view}
                onChange={setView}
                size="sm"
              />
              {view === "months" ? (
                <MonthGrid
                  startDate={startDate}
                  endDate={endDate}
                  onSelect={apply}
                  initialYear={
                    Number.parseInt(startDate.slice(0, 4), 10) || currentYear()
                  }
                />
              ) : (
                <CalendarRange
                  months={isMobile ? 1 : 2}
                  startDate={startDate}
                  endDate={endDate}
                  onRangeChange={setDateRange}
                />
              )}
              <div className="mt-1 border-t border-border-muted pt-3">
                <DateInputFields
                  startDate={startDate}
                  endDate={endDate}
                  onRangeChange={setDateRange}
                />
              </div>
            </div>
          </div>
        );
      }}
    </ResponsivePopover>
  );
}
