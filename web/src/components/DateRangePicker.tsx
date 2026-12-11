import { Calendar, ChevronLeft, ChevronRight, Grid3X3, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { ChevronProps, DateRange as RdpDateRange } from "react-day-picker";
import { DayPicker } from "react-day-picker";
import { BottomSheet } from "@/components/BottomSheet";
import { MonthGrid } from "@/components/MonthGrid";
import { SegmentedControl } from "@/components/SegmentedControl";
import { useIsMobile } from "@/hooks/useIsMobile";
import type { DateRange } from "@/lib/date-range";
import {
  formatRangeLabel,
  lastMonth,
  lastThreeMonths,
  lastYear,
  matchesPreset,
  thisMonth,
  thisYear,
} from "@/lib/date-range";
import { localISODate, parseDate } from "@/lib/format";
import { selectInputClass, triggerButtonClass } from "@/lib/input-styles";

import { useClickOutside } from "@/lib/use-click-outside";

// ─── Presets ───

const presets: Array<{ label: string; fn: () => DateRange }> = [
  { label: "This Month", fn: thisMonth },
  { label: "Last Month", fn: lastMonth },
  { label: "Last 3 Months", fn: lastThreeMonths },
  { label: "This Year", fn: thisYear },
  { label: "Last Year", fn: lastYear },
];

// ─── Preset sidebar ───

function Presets({
  startDate,
  endDate,
  onSelect,
}: {
  startDate: string;
  endDate: string;
  onSelect: (range: DateRange) => void;
}) {
  return (
    <div className="flex w-36 flex-col gap-0.5 border-r border-border-muted px-2 py-3">
      <p className="mb-1.5 px-2.5 text-xs font-medium tracking-wider text-muted-foreground/70 uppercase">
        Quick select
      </p>
      {presets.map((p) => {
        const active = matchesPreset(startDate, endDate, p.fn);
        return (
          <button
            key={p.label}
            type="button"
            onClick={() => onSelect(p.fn())}
            className={`rounded-md px-2.5 py-2 text-left text-sm transition-colors ${
              active
                ? "bg-accent font-medium text-accent-foreground"
                : "text-popover-foreground hover:bg-accent hover:text-accent-foreground"
            }`}
          >
            {p.label}
          </button>
        );
      })}
    </div>
  );
}

// ─── Calendar range picker ───

const CALENDAR_START = new Date(2024, 0);
const CALENDAR_END = new Date(2027, 11);

function CalendarRange({
  startDate,
  endDate,
  onRangeChange,
}: {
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
      numberOfMonths={2}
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

// ─── Date input fields ───

const dateInputClass = `w-[7.5rem] tabular-nums ${selectInputClass}`;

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

// ─── Shared content (used by both mobile + desktop) ───

function ViewToggleAndContent({
  view,
  setView,
  startDate,
  endDate,
  onSelect,
  onRangeChange,
  gridYear,
}: {
  view: "months" | "calendar";
  setView: (v: "months" | "calendar") => void;
  startDate: string;
  endDate: string;
  onSelect: (range: DateRange) => void;
  onRangeChange: (range: DateRange) => void;
  gridYear: number;
}) {
  return (
    <>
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
      <div className="mt-3">
        {view === "months" ? (
          <MonthGrid
            startDate={startDate}
            endDate={endDate}
            onSelect={onSelect}
            initialYear={gridYear}
          />
        ) : (
          <CalendarRange
            startDate={startDate}
            endDate={endDate}
            onRangeChange={onRangeChange}
          />
        )}
      </div>
    </>
  );
}

// ─── Orchestrator ───

interface DateRangePickerProps {
  startDate: string;
  endDate: string;
  setDateRange: (range: DateRange) => void;
}

export function DateRangePicker({
  startDate,
  endDate,
  setDateRange,
}: DateRangePickerProps) {
  const [open, setOpen] = useState(false);
  const [view, setView] = useState<"months" | "calendar">("months");
  const ref = useRef<HTMLDivElement>(null);
  const close = useCallback(() => setOpen(false), []);
  const isMobile = useIsMobile();
  useClickOutside(ref, open && !isMobile, close);

  const label = formatRangeLabel(startDate, endDate);

  // Default the month grid to the year of the current start date
  const gridYear = useMemo(
    () =>
      Number.parseInt(startDate.slice(0, 4), 10) || new Date().getFullYear(),
    [startDate],
  );

  const applyAndClose = useCallback(
    (range: DateRange) => {
      setDateRange(range);
      setOpen(false);
    },
    [setDateRange],
  );

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        aria-haspopup="dialog"
        className={triggerButtonClass}
      >
        <Calendar className="size-4 text-muted-foreground" />
        {label}
      </button>

      {open && isMobile && (
        <BottomSheet open variant="fullscreen" onClose={close}>
          <div className="flex h-full flex-col">
            <div className="flex items-center justify-between border-b border-border-muted px-4 py-3">
              <h2 className="text-sm font-medium text-foreground">
                Date range
              </h2>
              <button
                type="button"
                onClick={close}
                className="p-2 text-muted-foreground"
              >
                <X className="size-5" />
              </button>
            </div>
            <div className="flex gap-2 overflow-x-auto border-b border-border-muted px-4 py-2">
              {presets.map((p) => {
                const active = matchesPreset(startDate, endDate, p.fn);
                return (
                  <button
                    key={p.label}
                    type="button"
                    onClick={() => applyAndClose(p.fn())}
                    className={`shrink-0 rounded-full px-3 py-1.5 text-sm transition-colors ${
                      active
                        ? "bg-accent font-medium text-accent-foreground"
                        : "text-popover-foreground hover:bg-accent"
                    }`}
                  >
                    {p.label}
                  </button>
                );
              })}
            </div>
            <div className="flex-1 overflow-y-auto p-4">
              <ViewToggleAndContent
                view={view}
                setView={setView}
                startDate={startDate}
                endDate={endDate}
                onSelect={applyAndClose}
                onRangeChange={setDateRange}
                gridYear={gridYear}
              />
            </div>
            <div className="border-t border-border-muted px-4 py-3">
              <DateInputFields
                startDate={startDate}
                endDate={endDate}
                onRangeChange={setDateRange}
              />
            </div>
          </div>
        </BottomSheet>
      )}

      {open && !isMobile && (
        <div
          role="dialog"
          aria-label="Choose date range"
          className="absolute right-0 top-full z-50 mt-1.5 flex overflow-hidden rounded-xl border border-border bg-popover shadow-lg"
        >
          <Presets
            startDate={startDate}
            endDate={endDate}
            onSelect={applyAndClose}
          />
          <div className="flex flex-col gap-3 p-4">
            <ViewToggleAndContent
              view={view}
              setView={setView}
              startDate={startDate}
              endDate={endDate}
              onSelect={applyAndClose}
              onRangeChange={setDateRange}
              gridYear={gridYear}
            />
            <div className="mt-1 border-t border-border-muted pt-3">
              <DateInputFields
                startDate={startDate}
                endDate={endDate}
                onRangeChange={setDateRange}
              />
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
