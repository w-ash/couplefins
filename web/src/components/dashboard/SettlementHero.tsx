import { ArrowRight, CheckCircle2 } from "lucide-react";
import { Link } from "react-router";
import type { DashboardResponse } from "@/api/generated/model";
import { PersonBadge } from "@/components/PersonBadge";
import { cn } from "@/lib/cn";
import { formatCurrency, formatMonthSpan } from "@/lib/format";
import { heroCardClass } from "@/lib/layout";
import { usePersonMaps } from "@/lib/persons";

const eyebrowClass =
  "mb-1 text-center text-xs font-medium tracking-wider text-muted-foreground uppercase";

/**
 * The requested year's balance, precomputed server-side: the same row the
 * Settle Up hero renders for that year. It links to Settle Up while a balance
 * is open.
 */
export function SettlementHero({ data }: { data: DashboardResponse }) {
  const { getPersonName, getPersonColor } = usePersonMaps(data.persons);
  const { year, charged, paid, balance, span } = data.settlement_year;

  if (!balance) {
    return (
      <div className={cn(heroCardClass, "p-4 sm:p-6")}>
        <p className={eyebrowClass}>Settlement</p>
        <p className="flex items-center justify-center gap-2 text-base font-semibold text-primary sm:text-lg">
          <CheckCircle2 className="size-5" />
          {charged ? `${year} is settled` : `Nothing to settle in ${year}`}
        </p>
      </div>
    );
  }

  const me = data.scope === "personal" ? data.current_person_id : null;
  const fromName = getPersonName(balance.from_person_id);
  const toName = getPersonName(balance.to_person_id ?? "");
  const amount = (
    <span className="tabular-nums">{formatCurrency(balance.amount)}</span>
  );

  return (
    <Link
      to="/settle"
      className={cn(
        heroCardClass,
        "block p-4 transition-colors hover:bg-muted/50 sm:p-6",
      )}
    >
      <p className={eyebrowClass}>Balance for {year}</p>
      <p className="text-center text-base font-semibold text-foreground sm:text-lg">
        {me && balance.from_person_id === me ? (
          <>
            You owe {toName} {amount}
          </>
        ) : me && balance.to_person_id === me ? (
          <>
            {fromName} owes you {amount}
          </>
        ) : (
          <>
            <PersonBadge
              name={fromName}
              accentColor={getPersonColor(balance.from_person_id)}
              size="base"
            />{" "}
            owes {toName} {amount}
          </>
        )}
      </p>
      {span && (
        <p className="mt-1 text-center text-xs text-muted-foreground">
          covers {formatMonthSpan(span)}
        </p>
      )}
      {/* The working line: the headline is never a bare number to take on trust. */}
      {paid && (
        <p className="mt-1 text-center text-xs text-muted-foreground tabular-nums">
          {formatCurrency(charged?.amount ?? 0)} charged,{" "}
          {formatCurrency(paid.amount)} paid in {year}
        </p>
      )}
      <p className="mt-1 text-center text-sm text-primary">
        Settle Up <ArrowRight className="ml-1 inline size-3.5" />
      </p>
    </Link>
  );
}
