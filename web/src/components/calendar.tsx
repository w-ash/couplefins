import { ChevronLeft, ChevronRight } from "lucide-react";
import type { ChevronProps } from "react-day-picker";
import { formatFullDate, localISODate, MONTHS, parseDate } from "@/lib/format";

const navButton =
  "size-7 inline-flex items-center justify-center rounded-md text-muted-foreground hover:bg-muted transition-colors";

/** The look of every calendar; a range adds its ends and its middle. */
export const CALENDAR_CLASSES = {
  months: "flex gap-4",
  month: "flex flex-col gap-2",
  month_caption: "flex justify-center items-center h-8",
  caption_label: "text-sm font-medium text-popover-foreground",
  nav: "flex items-center justify-between absolute inset-x-3 top-3",
  button_previous: navButton,
  button_next: navButton,
  weekdays: "flex",
  weekday: "w-9 text-center text-xs font-medium text-muted-foreground",
  week: "flex",
  day: "relative size-9 text-center text-sm",
  day_button:
    "relative inline-flex size-9 items-center justify-center rounded-md text-popover-foreground transition-colors hover:bg-accent",
  selected:
    "[&>button]:bg-primary [&>button]:text-primary-foreground [&>button]:rounded-md",
  today: "[&>button]:font-bold",
  disabled: "[&>button]:text-muted-foreground/30 [&>button]:cursor-not-allowed",
  chevron: "size-4",
  root: "relative",
};

/** A day's name holds its number as its button shows it ("Dec 1, 2026"). */
export const CALENDAR_LABELS = {
  labelDayButton: (day: Date) => formatFullDate(localISODate(day)),
};

export function CalendarChevron({ orientation }: ChevronProps) {
  return orientation === "left" ? (
    <ChevronLeft className="size-4" />
  ) : (
    <ChevronRight className="size-4" />
  );
}

/** Whether `text` is a day as YYYY-MM-DD. */
export function isDay(text: string): boolean {
  return (
    /^\d{4}-\d{2}-\d{2}$/.test(text) && localISODate(parseDate(text)) === text
  );
}

/**
 * A typed day as YYYY-MM-DD: that form, "Dec 22" or "12/22", these two with a year or
 * without. With none it is the next such day from `today`, or the last for a day that has
 * passed (`past`). Null for anything else.
 */
export function parseDay(
  text: string,
  past = false,
  today = localISODate(),
): string | null {
  const typed = text.trim();
  if (isDay(typed)) return typed;
  const [, name, number, date, year] =
    typed.match(
      /^(?:([a-z]{3,})\.?\s*|(\d{1,2})\/)(\d{1,2})(?:[,/\s]+(\d{4}|\d{2}))?$/i,
    ) ?? [];
  if (!date) return null;
  const month = name
    ? MONTHS.findIndex((m) => m.toLowerCase().startsWith(name.toLowerCase())) +
      1
    : Number(number);
  const inYear = (y: number) =>
    `${y}-${String(month).padStart(2, "0")}-${date.padStart(2, "0")}`;
  if (year) {
    const day = inYear(Number(year.padStart(4, "20")));
    return isDay(day) ? day : null;
  }
  // Feb 29 comes round within eight years.
  const from = Number(today.slice(0, 4));
  const years = Array.from({ length: 9 }, (_, n) =>
    inYear(past ? from - n : from + n),
  );
  const near = (day: string) => (past ? day <= today : day >= today);
  return years.find((day) => isDay(day) && near(day)) ?? null;
}
