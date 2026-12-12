import { CheckCircle2, Circle, Clock, type LucideIcon } from "lucide-react";
import type { LedgerMonthResponse } from "@/api/generated/model";
import { type People, Person } from "@/components/settle/people";
import { ToneBadge } from "@/components/ToneBadge";
import { formatCurrency, formatShortDate } from "@/lib/format";
import { type MonthPaidState, monthPaidState } from "@/lib/ledger";
import type { Tone } from "@/lib/tone";

const STATUS_CHIP: Record<
  MonthPaidState,
  { icon: LucideIcon; tone: Tone; label: string; dated: boolean }
> = {
  settled: {
    icon: CheckCircle2,
    tone: "primary",
    label: "settled",
    dated: true,
  },
  paid: { icon: CheckCircle2, tone: "muted", label: "paid", dated: true },
  partial: {
    icon: Clock,
    tone: "warning",
    label: "partially settled",
    dated: false,
  },
  unpaid: { icon: Circle, tone: "muted", label: "unpaid", dated: false },
};

/** A month's state in the app's words, dated by its newest covering payment. */
export function MonthStatus({
  month,
  paidOn,
}: {
  month: LedgerMonthResponse;
  paidOn: string | null;
}) {
  const { icon, tone, label, dated } = STATUS_CHIP[monthPaidState(month)];
  return (
    <ToneBadge tone={tone} icon={icon}>
      {dated && paidOn ? `${label} ${formatShortDate(paidOn)}` : label}
    </ToneBadge>
  );
}

/**
 * A month's balance as a bare amount. The year's hero names the direction, so the
 * month names its person only when it runs the other way.
 */
export function MonthBalance({
  month,
  people,
}: {
  month: LedgerMonthResponse;
  people: People;
}) {
  const { balance } = month;
  if (!balance) return <>No balance</>;
  return (
    <>
      {month.runs_against_year && (
        <>
          <Person people={people} id={balance.from_person_id} /> owes{" "}
        </>
      )}
      <span className="tabular-nums text-foreground">
        {formatCurrency(balance.amount)}
      </span>
    </>
  );
}
