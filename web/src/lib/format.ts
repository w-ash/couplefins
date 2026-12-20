import { useCallback } from "react";
import { useSearchParams } from "react-router";
import { useEditSearchParams } from "@/hooks/useSearchParam";

export const MONTHS = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];

export const SHORT_MONTHS = MONTHS.map((m) => m.slice(0, 3));

/** Month and year: "Sep 2026" (short) or "September 2026" (long). */
export function formatMonthYear(
  year: number,
  month: number,
  style: "short" | "long" = "short",
): string {
  return `${(style === "long" ? MONTHS : SHORT_MONTHS)[month - 1]} ${year}`;
}

export function currentYear(): number {
  return new Date().getFullYear();
}

export function currentMonth(): number {
  return new Date().getMonth() + 1;
}

// Local (browser) calendar date as YYYY-MM-DD — NOT `toISOString()`, which
// converts to UTC and can land on the wrong day for the entire US evening.
// Used to tell the backend what day it actually is for the user.
export function localISODate(d: Date = new Date()): string {
  const year = d.getFullYear();
  const month = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

const dateFmt = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
});

const dateTimeFmt = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  hour: "numeric",
  minute: "2-digit",
});

const currencyFmt = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
});

const compactCurrencyFmt = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  notation: "compact",
  maximumFractionDigits: 1,
});

/** A YYYY-MM-DD date at local midnight. */
export function parseDate(dateStr: string): Date {
  return new Date(`${dateStr}T00:00:00`);
}

export function formatDate(dateStr: string): string {
  return dateFmt.format(parseDate(dateStr));
}

// Short "Mon DD" format for an ISO timestamp (e.g. settlement.settled_at).
export function formatShortDate(iso: string): string {
  return dateFmt.format(new Date(iso));
}

const fullDateFmt = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  year: "numeric",
});

/** "Dec 9" for a YYYY-MM-DD date of this year, and "Dec 9, 2027" for one of another. */
export function formatDay(date: string, today = localISODate()): string {
  return date.slice(0, 4) === today.slice(0, 4)
    ? formatDate(date)
    : formatFullDate(date);
}

/** "Dec 9, 2026" for a YYYY-MM-DD date or an ISO timestamp. */
export function formatFullDate(value: string): string {
  const date = value.length === 10 ? parseDate(value) : new Date(value);
  return fullDateFmt.format(date);
}

export function formatDateTime(isoString: string): string {
  return dateTimeFmt.format(new Date(isoString));
}

export function formatCurrency(amount: number): string {
  return currencyFmt.format(amount);
}

/** "a · b · c", without the empty parts. */
export function dotted(
  ...parts: (string | null | undefined | false)[]
): string {
  return parts.filter(Boolean).join(" · ");
}

/** An amount, or a decimal string from the API, as currency; an em dash when absent. */
export function formatMoney(value: string | number | null): string {
  return value === null ? "—" : formatCurrency(Number(value));
}

/** "$12.5K" for an axis tick. */
export function formatCompactCurrency(amount: number): string {
  return compactCurrencyFmt.format(amount);
}

/** A percent with a fixed number of decimals, e.g. "6.00%" for (6, 2). */
export function formatPercent(value: number, digits = 1): string {
  return `${value.toFixed(digits)}%`;
}

// Half-cent: any amount within this of zero is indistinguishable from $0.00
// once formatted to two decimals. Use for "is this balance settled?" checks.
export const CURRENCY_EPSILON = 0.005;

export function isZeroCurrency(amount: number): boolean {
  return Math.abs(amount) < CURRENCY_EPSILON;
}

// Renders amounts with explicit + / − signs, except a near-zero value renders
// as $0.00. Uses the proper minus sign (U+2212), not a hyphen.
export function formatSignedCurrency(amount: number): string {
  if (isZeroCurrency(amount)) return formatCurrency(0);
  const sign = amount > 0 ? "+" : "−";
  return `${sign}${formatCurrency(Math.abs(amount))}`;
}

export function plural(word: string, count: number): string {
  return `${count} ${word}${count !== 1 ? "s" : ""}`;
}

// The chat backend wraps user-originated strings (merchants, tags, notes) in
// <user_data> tags for the model only — tool-result summaries arrive here
// pre-stripped. The model can still echo the tags into its prose, so strip
// them before rendering assistant message text.
export function stripUserData(value: string): string {
  return value.replaceAll(/<\/?user_data>/g, "");
}

export function amountColorClass(amount: number): string {
  return amount < 0 ? "text-negative" : "text-positive";
}

export function getDeltaColorClass(pct: number): string {
  if (pct <= 0) return "text-positive";
  if (pct > 25) return "text-destructive";
  return "text-foreground";
}

export function formatSplit(payerPercentage: number | null): string {
  return `${payerPercentage ?? 50}%`;
}

export function parsePercent(value: string): number | null {
  const parsed = Number.parseInt(value, 10);
  return !Number.isNaN(parsed) && parsed >= 0 && parsed <= 100 ? parsed : null;
}

// Complementary rounding in integer cents, matching src/domain/splits.py:
// the payer share rounds half-up, the other share absorbs the remainder so
// the two always sum to the transaction amount.
export function computeShares(
  absAmount: number,
  payerPct: number,
): { payerShare: number; otherShare: number } {
  const totalCents = Math.round(absAmount * 100);
  const payerCents = Math.round((totalCents * payerPct) / 100);
  return {
    payerShare: payerCents / 100,
    otherShare: (totalCents - payerCents) / 100,
  };
}

interface SettlementShape {
  amount: number;
  from_person_id: string;
  to_person_id?: string;
}

export function buildSettlementLabel(
  settlement: SettlementShape | null,
  personNames: Map<string, string>,
  opts?: { settledLabel?: string; includeToName?: boolean },
): string {
  if (!settlement || settlement.amount === 0)
    return opts?.settledLabel ?? "Settled";
  const fromName = personNames.get(settlement.from_person_id) ?? "Unknown";
  if (opts?.includeToName && settlement.to_person_id) {
    const toName = personNames.get(settlement.to_person_id) ?? "";
    return `${fromName} owes ${toName} ${formatCurrency(settlement.amount)}`;
  }
  return `${fromName} owes ${formatCurrency(settlement.amount)}`;
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

const relFmt = new Intl.RelativeTimeFormat("en", { numeric: "auto" });

export function formatRelativeTime(isoString: string): string {
  const thenDate = new Date(isoString);
  const diffSeconds = Math.round((thenDate.getTime() - Date.now()) / 1000);
  const absDiff = Math.abs(diffSeconds);

  if (absDiff < 60) return "just now";
  if (absDiff < 3600)
    return relFmt.format(Math.round(diffSeconds / 60), "minute");
  if (absDiff < 86400)
    return relFmt.format(Math.round(diffSeconds / 3600), "hour");
  if (absDiff < 2592000)
    return relFmt.format(Math.round(diffSeconds / 86400), "day");

  return dateFmt.format(thenDate);
}

export function formatDateRange(
  start: string | null,
  end: string | null,
): string | null {
  if (!start || !end) return null;
  const s = parseDate(start);
  const e = parseDate(end);
  const sMonth = SHORT_MONTHS[s.getMonth()];
  const eMonth = SHORT_MONTHS[e.getMonth()];
  if (sMonth === eMonth)
    return `${sMonth} ${s.getDate()}\u2009\u2013\u2009${e.getDate()}`;
  return `${sMonth} ${s.getDate()}\u2009\u2013\u2009${eMonth} ${e.getDate()}`;
}

interface MonthSpanShape {
  start: { year: number; month: number };
  end: { year: number; month: number };
}

// Month-level span label for the settlement ledger: "Mar–May" within a year,
// "Mar 2025 – May 2026" across years, "March" for a single month.
// Day-level ranges are formatDateRange's job — don't conflate them.
export function formatMonthSpan(span: MonthSpanShape): string {
  const { start, end } = span;
  if (start.year === end.year && start.month === end.month) {
    return MONTHS[start.month - 1];
  }
  if (start.year === end.year) {
    return `${SHORT_MONTHS[start.month - 1]}–${SHORT_MONTHS[end.month - 1]}`;
  }
  return `${formatMonthYear(start.year, start.month)} – ${formatMonthYear(end.year, end.month)}`;
}

/** The period named in the URL, `undefined` where it names none. Never null:
 * the generated client serializes null as the string "null". */
export function useMonthYearParams(): { year?: number; month?: number } {
  const [searchParams] = useSearchParams();
  return {
    year: Number(searchParams.get("year")) || undefined,
    month: Number(searchParams.get("month")) || undefined,
  };
}

/** Returns the one writer of the URL's `?year&month`; other params stay. */
export function useSetMonthParams() {
  const [, edit] = useEditSearchParams();
  return useCallback(
    (
      period: { year: number; month: number },
      options?: { replace?: boolean },
    ) =>
      edit((next) => {
        next.set("year", String(period.year));
        next.set("month", String(period.month));
      }, options),
    [edit],
  );
}

export function useMonthYear(): { year: number; month: number } {
  const { year, month } = useMonthYearParams();
  return { year: year ?? currentYear(), month: month ?? currentMonth() };
}

/** The period a page shows: the URL's when it names one, otherwise the month
 * the server resolved — the latest month with household spending. The URL wins
 * so the label tracks the click through the keyed refetch, while the response
 * is briefly undefined; the two never disagree once it lands, because
 * `resolve_period` echoes back the period the URL named. Today's date only
 * completes a half-named period (a `?month=5` link), so the picker has a label
 * to render until the response fills in the other half. `pickerValue` stays
 * null while the month is unknown, so the picker sits inert instead of
 * flashing today's date. */
export function useResolvedPeriod(resolved?: { year: number; month: number }): {
  year: number;
  month: number;
  pickerValue: { year: number; month: number } | null;
} {
  const { year: urlYear, month: urlMonth } = useMonthYearParams();
  const year = urlYear ?? resolved?.year ?? currentYear();
  const month = urlMonth ?? resolved?.month ?? currentMonth();
  return {
    year,
    month,
    pickerValue:
      urlYear !== undefined || urlMonth !== undefined || resolved
        ? { year, month }
        : null,
  };
}
