import type {
  LedgerMonthResponse,
  LedgerSettlementResponse,
  LedgerYearResponse,
  MonthReference,
  SettlementCandidateResponse,
  SettlementPortionResponse,
} from "@/api/generated/model";
import {
  currentYear,
  formatMonthYear,
  MONTHS,
  SHORT_MONTHS,
} from "@/lib/format";

// Every number on Settle Up arrives precomputed from the API — this module
// only decides which slice of the ledger a view is looking at. No arithmetic
// on money.

/**
 * Selectable years, oldest first.
 *
 * The API guarantees every activity year plus the current year, so the served
 * list is trusted as-is; only an empty response falls back to the current year
 * to keep the default selection valid.
 */
export function ledgerYears(years: LedgerYearResponse[]): number[] {
  if (years.length === 0) return [currentYear()];
  return years.map((y) => y.year).sort((a, b) => a - b);
}

/**
 * The year the page should open on.
 *
 * The current year, which is what the couple is settling — except before it
 * has any activity at all (the January case), where opening on an empty year
 * would hide a balance left over from the year just ended. Then it falls back
 * to the oldest year still carrying a balance, or the newest with activity.
 */
export function defaultLedgerYear(years: LedgerYearResponse[]): number {
  const thisYear = currentYear();
  const hasActivity = (y: LedgerYearResponse) =>
    y.charged !== null || y.paid !== null;
  if (years.some((y) => y.year === thisYear && hasActivity(y))) {
    return thisYear;
  }
  const open = years.filter((y) => y.balance !== null);
  if (open.length > 0) return Math.min(...open.map((y) => y.year));
  const active = years.filter(hasActivity);
  if (active.length > 0) return Math.max(...active.map((y) => y.year));
  return thisYear;
}

/** The ledger entry for one calendar month, or null when it has no row. */
export function findMonth(
  months: LedgerMonthResponse[],
  year: number,
  month: number,
): LedgerMonthResponse | null {
  return months.find((m) => m.year === year && m.month === month) ?? null;
}

/**
 * The settlements whose recorded portions touch a year — or, with `month`,
 * one specific month.
 */
export function settlementsTouching(
  settlements: LedgerSettlementResponse[],
  year: number,
  month?: number,
): LedgerSettlementResponse[] {
  return settlements.filter((s) =>
    (s.portions ?? []).some(
      (p) => p.year === year && (month === undefined || p.month === month),
    ),
  );
}

/**
 * The month a payment settles: its oldest recorded portion, falling back to
 * the local month of `settled_at` when no portions were recorded.
 */
export function attributedMonth(s: LedgerSettlementResponse): MonthReference {
  const first = s.portions?.[0];
  if (first) return { year: first.year, month: first.month };
  const settled = new Date(s.settled_at);
  return { year: settled.getFullYear(), month: settled.getMonth() + 1 };
}

/**
 * The months a settlement's portions cover, named for a reader looking at
 * `viewYear`.
 *
 * A single portion always equals the settlement amount, so the label carries no
 * money — the amount is stated once, in its own column. Three or more
 * consecutive months in one year collapse to a span, which is what a waiver
 * across a whole year reduces to; anything longer than three scattered months
 * is capped so a twelve-portion lump cannot widen the table. Months outside
 * `viewYear` carry their year.
 */
export function formatPortionPeriod(
  portions: SettlementPortionResponse[],
  viewYear: number,
): string {
  if (portions.length === 0) return "—";

  const sorted = [...portions].sort(
    (a, b) => a.year - b.year || a.month - b.month,
  );
  const name = (p: SettlementPortionResponse, short: boolean) => {
    const names = short ? SHORT_MONTHS : MONTHS;
    return p.year === viewYear
      ? names[p.month - 1]
      : formatMonthYear(p.year, p.month);
  };

  const first = sorted[0];
  const last = sorted[sorted.length - 1];
  if (sorted.length === 1) return name(first, false);

  const consecutive = sorted.every(
    (p, i) => i === 0 || monthIndex(p) === monthIndex(sorted[i - 1]) + 1,
  );
  if (consecutive && sorted.length >= 3) {
    return `${name(first, true)} – ${name(last, true)}`;
  }

  const shown = sorted.slice(0, 3).map((p) => name(p, true));
  const rest = sorted.length - shown.length;
  return rest > 0 ? `${shown.join(", ")} +${rest}` : shown.join(", ");
}

/** Months since year zero — lets a span test span a year boundary. */
function monthIndex(p: SettlementPortionResponse): number {
  return p.year * 12 + p.month;
}

/** One key per calendar month, for lookups and React keys. */
export function ledgerMonthKey(m: MonthReference): string {
  return `${m.year}-${m.month}`;
}

/** When the newest payment covering each month landed, by `ledgerMonthKey`. */
export function newestPaymentByMonth(
  settlements: LedgerSettlementResponse[],
): Map<string, string> {
  const newest = new Map<string, string>();
  for (const s of settlements) {
    for (const p of s.portions ?? []) {
      const key = ledgerMonthKey(p);
      const prev = newest.get(key);
      if (prev === undefined || s.settled_at > prev) {
        newest.set(key, s.settled_at);
      }
    }
  }
  return newest;
}

/** A bank transfer leg picked to record a settlement. */
export type SelectedCandidate = Pick<
  SettlementCandidateResponse,
  "id" | "date" | "amount" | "merchant" | "payer_person_id"
>;

/**
 * The amount the picked legs settle: the larger side of a sent/received pair,
 * in integer cents, since a float sum of two transfers would persist dust like
 * 20.369999999999997 and the month would never net to zero.
 */
export function computeSettlementAmount(
  candidates: SelectedCandidate[],
): number {
  const cents = (n: number) => Math.round(Math.abs(n) * 100);
  const side = (sign: 1 | -1) =>
    candidates
      .filter((c) => (c.amount >= 0 ? 1 : -1) === sign)
      .reduce((sum, c) => sum + cents(c.amount), 0);
  return Math.max(side(1), side(-1)) / 100;
}

/**
 * Who paid whom, read from the legs: a negative leg's payer is the sender, a
 * positive leg's payer the recipient. A single leg fills the other side with
 * the other member of the couple. Contradictory legs (two senders, two
 * recipients, or the same person on both sides) yield null, never a guess
 * from the outstanding-balance direction.
 */
export function deriveSettlementDirection(
  candidates: SelectedCandidate[],
  persons: Array<{ id: string }>,
): { from_person_id: string; to_person_id: string } | null {
  const payers = (keep: (amount: number) => boolean) => [
    ...new Set(
      candidates.filter((c) => keep(c.amount)).map((c) => c.payer_person_id),
    ),
  ];
  const senders = payers((a) => a < 0);
  const recipients = payers((a) => a > 0);
  if (senders.length > 1 || recipients.length > 1) return null;
  if (senders.length + recipients.length === 0) return null;
  const other = (id: string | null | undefined) =>
    persons.find((p) => p.id !== id)?.id ?? null;
  const from = senders[0] ?? other(recipients[0]);
  const to = recipients[0] ?? other(senders[0]);
  if (from === null || to === null || from === to) return null;
  return { from_person_id: from, to_person_id: to };
}

/**
 * The candidate legs as transfers: each sent leg paired with a received leg of
 * the same amount from the other person, nearest date first, and the legs left
 * over on their own. Both lists are largest amount first.
 */
export function pairTransfers<T extends SelectedCandidate>(
  candidates: T[],
): { pairs: T[][]; singles: T[][] } {
  const cents = (c: T) => Math.round(c.amount * 100);
  const byDate = [...candidates].sort((a, b) => a.date.localeCompare(b.date));
  const used = new Set<string>();
  const pairs: T[][] = [];
  const singles: T[][] = [];
  for (const leg of byDate) {
    if (used.has(leg.id)) continue;
    used.add(leg.id);
    // Every unused leg is dated on or after this one, so the first match is the nearest.
    const other = byDate.find(
      (o) =>
        !used.has(o.id) &&
        cents(o) === -cents(leg) &&
        o.payer_person_id !== leg.payer_person_id,
    );
    if (other) used.add(other.id);
    (other ? pairs : singles).push(other ? [leg, other] : [leg]);
  }
  const largestFirst = (a: T[], b: T[]) =>
    Math.abs(b[0].amount) - Math.abs(a[0].amount);
  return {
    pairs: pairs.sort(largestFirst),
    singles: singles.sort(largestFirst),
  };
}

/** How far a month's payments got: none, some, all of it, or past it. */
export type MonthPaidState = "unpaid" | "partial" | "settled" | "paid";

/**
 * A month's state in the app's words. A month paid past zero shows its
 * balance running back the other way, or holds no charge at all: it is
 * "paid", not partly settled.
 */
export function monthPaidState(m: LedgerMonthResponse): MonthPaidState {
  if (m.status === "settled") return "settled";
  if (m.status === "unpaid") return "unpaid";
  const pastZero =
    m.charged === null || m.balance?.from_person_id === m.charged.to_person_id;
  return pastZero ? "paid" : "partial";
}
