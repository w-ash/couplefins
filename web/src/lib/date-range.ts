import { useCallback, useMemo } from "react";
import { useSearchParams } from "react-router";
import { formatFullDate, formatMonthYear, localISODate } from "./format";

export interface DateRange {
  startDate: string;
  endDate: string;
}

function lastDayOfMonth(year: number, month: number): number {
  return new Date(year, month, 0).getDate();
}

export function monthStartEnd(
  year: number,
  month: number,
): { startDate: string; endDate: string } {
  return {
    startDate: localISODate(new Date(year, month - 1, 1)),
    endDate: localISODate(new Date(year, month, 0)),
  };
}

export function thisMonth(): DateRange {
  const now = new Date();
  return monthStartEnd(now.getFullYear(), now.getMonth() + 1);
}

export function lastMonth(): DateRange {
  const now = new Date();
  const d = new Date(now.getFullYear(), now.getMonth() - 1, 1);
  return monthStartEnd(d.getFullYear(), d.getMonth() + 1);
}

export function lastThreeMonths(): DateRange {
  const now = new Date();
  const start = new Date(now.getFullYear(), now.getMonth() - 2, 1);
  return {
    startDate: monthStartEnd(start.getFullYear(), start.getMonth() + 1)
      .startDate,
    endDate: monthStartEnd(now.getFullYear(), now.getMonth() + 1).endDate,
  };
}

export function thisYear(): DateRange {
  const now = new Date();
  return {
    startDate: `${now.getFullYear()}-01-01`,
    endDate: localISODate(now),
  };
}

export function lastYear(): DateRange {
  const y = new Date().getFullYear() - 1;
  return { startDate: `${y}-01-01`, endDate: `${y}-12-31` };
}

export function matchesPreset(
  startDate: string,
  endDate: string,
  presetFn: () => DateRange,
): boolean {
  const preset = presetFn();
  return startDate === preset.startDate && endDate === preset.endDate;
}

export function stepMonth(
  y: number,
  m: number,
  delta: 1 | -1,
): [number, number] {
  const next = m + delta;
  if (next > 12) return [y + 1, 1];
  if (next < 1) return [y - 1, 12];
  return [y, next];
}

export function monthAtOrAfter(
  y: number,
  m: number,
  floorY: number,
  floorM: number,
): boolean {
  return y > floorY || (y === floorY && m >= floorM);
}

export function isSingleMonth(
  startDate: string,
  endDate: string,
): { year: number; month: number } | null {
  const [sy, sm, sd] = startDate.split("-").map(Number);
  const [ey, em, ed] = endDate.split("-").map(Number);
  if (sy !== ey || sm !== em || sd !== 1) return null;
  const last = lastDayOfMonth(ey, em);
  if (ed !== last) return null;
  return { year: sy, month: sm };
}

export function formatRangeLabel(startDate: string, endDate: string): string {
  const single = isSingleMonth(startDate, endDate);
  if (single) {
    return formatMonthYear(single.year, single.month, "long");
  }
  return `${formatFullDate(startDate)} \u2013 ${formatFullDate(endDate)}`;
}

export function useDateRange() {
  const [searchParams, setSearchParams] = useSearchParams();

  const { startDate, endDate } = useMemo(() => {
    const sd = searchParams.get("startDate");
    const ed = searchParams.get("endDate");
    if (sd && ed) return { startDate: sd, endDate: ed };
    // A link may name one month as year and month instead.
    const y = searchParams.get("year");
    const m = searchParams.get("month");
    if (y && m) return monthStartEnd(Number(y), Number(m));
    return thisMonth();
  }, [searchParams]);

  const setDateRange = useCallback(
    (range: DateRange) => {
      setSearchParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          next.delete("year");
          next.delete("month");
          next.set("startDate", range.startDate);
          next.set("endDate", range.endDate);
          return next;
        },
        { replace: true },
      );
    },
    [setSearchParams],
  );

  const singleMonth = useMemo(
    () => isSingleMonth(startDate, endDate),
    [startDate, endDate],
  );

  return { startDate, endDate, setDateRange, singleMonth };
}
