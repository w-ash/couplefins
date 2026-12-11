import { Plus } from "lucide-react";
import { useState } from "react";
import {
  useAddLoanPaymentObligations,
  useListLoans,
} from "@/api/generated/house/house";
import type { LoanResponse, PastLoanResponse } from "@/api/generated/model";
import { Button } from "@/components/Button";
import { FormError } from "@/components/form";
import {
  type LoanAction,
  LoanActionDialog,
} from "@/components/house/LoanActionDialogs";
import { LoanDialog } from "@/components/house/LoanDialog";
import { InlineSuccess } from "@/components/InlineSuccess";
import { PersonBadge } from "@/components/PersonBadge";
import { Pill } from "@/components/Pill";
import { Section, SectionEmpty, SectionList } from "@/components/Section";
import { StatsGrid } from "@/components/StatsGrid";
import { cn } from "@/lib/cn";
import {
  formatCurrency,
  formatDate,
  formatPercent,
  plural,
} from "@/lib/format";
import {
  detailsSummaryClass,
  LOAN_KIND_LABELS,
  type Owner,
  ownerAmount,
} from "@/lib/house";
import { selectInputClass } from "@/lib/input-styles";
import { nestedCardClass } from "@/lib/layout";
import { usePersonMaps } from "@/lib/persons";
import { useInvalidate } from "@/lib/query-keys";

const PAYMENT_COUNTS = Array.from({ length: 12 }, (_, i) => i + 1);

function AddPaymentsControl({ loan }: { loan: LoanResponse }) {
  const invalidate = useInvalidate("house");
  const [months, setMonths] = useState(3);
  const [added, setAdded] = useState<number | null>(null);
  const mutation = useAddLoanPaymentObligations({
    mutation: {
      onSuccess: (res) => {
        invalidate();
        setAdded(res.length);
      },
    },
  });
  return (
    <div className="flex flex-wrap items-center gap-2">
      <label className="sr-only" htmlFor={`payments-${loan.id}`}>
        Payments to add for {loan.name}
      </label>
      <select
        id={`payments-${loan.id}`}
        value={months}
        onChange={(e) => {
          setMonths(Number(e.target.value));
          setAdded(null);
        }}
        className={cn("w-20", selectInputClass)}
      >
        {PAYMENT_COUNTS.map((n) => (
          <option key={n} value={n}>
            {n}
          </option>
        ))}
      </select>
      <Button
        variant="secondary"
        size="sm"
        loading={mutation.isPending}
        aria-label={`Add next ${months} payments for ${loan.name}`}
        onClick={() => {
          setAdded(null);
          mutation.mutate({ loanId: loan.id, data: { months } });
        }}
      >
        Add next {months} payments
      </Button>
      {added !== null &&
        (added > 0 ? (
          <InlineSuccess>Added {plural("payment", added)}</InlineSuccess>
        ) : (
          <span className="text-sm text-muted-foreground" role="status">
            Nothing to add
          </span>
        ))}
      <FormError error={mutation.error} fallback="Failed to add payments" />
    </div>
  );
}

function PastLoans({
  pastLoans,
  loanName,
}: {
  pastLoans: PastLoanResponse[];
  loanName: (id: string) => string | undefined;
}) {
  if (pastLoans.length === 0) return null;
  return (
    <details className="mt-4 text-sm">
      <summary className={detailsSummaryClass}>
        Past loans ({pastLoans.length})
      </summary>
      <SectionList className="mt-2">
        {pastLoans.map((p) => {
          const replacement = p.replaced_by_loan_id
            ? loanName(p.replaced_by_loan_id)
            : undefined;
          return (
            <li key={p.id} className="py-2">
              <p className="flex flex-wrap items-baseline gap-x-2">
                <span className="font-medium">{p.name}</span>
                <span className="text-muted-foreground">{p.lender}</span>
              </p>
              <p className="text-xs text-muted-foreground">
                Closed {formatDate(p.closed_on)}
                {replacement && ` · replaced by ${replacement}`}
              </p>
            </li>
          );
        })}
      </SectionList>
    </details>
  );
}

export function LoansSection({
  loans,
  pastLoans,
  owners,
  example,
}: {
  example: boolean;
  loans: LoanResponse[];
  pastLoans: PastLoanResponse[];
  owners: Owner[];
}) {
  const { getPersonColor } = usePersonMaps(owners);
  const { data: records = [] } = useListLoans();
  /** The open loan form: a new loan, or the loan being replaced. */
  const [form, setForm] = useState<LoanResponse | "new" | null>(null);
  const [action, setAction] = useState<{
    kind: LoanAction;
    loan: LoanResponse;
  } | null>(null);

  const loanName = (id: string) =>
    [...loans, ...pastLoans].find((l) => l.id === id)?.name;

  return (
    <Section
      example={example}
      id="house-loans"
      title="Loans"
      description="What is owed on the house and who pays what."
      action={
        <Button
          variant="secondary"
          icon={<Plus className="size-4" />}
          onClick={() => setForm("new")}
        >
          Record a loan
        </Button>
      }
    >
      {loans.length === 0 ? (
        <SectionEmpty>No loans recorded yet.</SectionEmpty>
      ) : (
        <div className="space-y-4">
          {loans.map((loan) => {
            const tag = records.find((r) => r.id === loan.id)?.tag;
            return (
              <div key={loan.id} className={nestedCardClass}>
                <div className="mb-3 flex flex-wrap items-baseline gap-x-2 gap-y-1">
                  <h3 className="font-medium text-foreground">{loan.name}</h3>
                  <span className="text-sm text-muted-foreground">
                    {loan.lender}
                  </span>
                  <Pill>{LOAN_KIND_LABELS[loan.kind]}</Pill>
                </div>
                <StatsGrid
                  stats={[
                    { label: "Balance", value: formatCurrency(loan.balance) },
                    {
                      label: "Rate",
                      value: formatPercent(loan.rate_percent, 2),
                    },
                    { label: "Payment", value: formatCurrency(loan.payment) },
                    {
                      label: "Next due",
                      value: loan.next_due ? formatDate(loan.next_due) : "—",
                    },
                  ]}
                />
                <p className="mt-2 text-xs text-muted-foreground">
                  Statement {formatCurrency(loan.statement_balance)} as of{" "}
                  {formatDate(loan.statement_balance_as_of)}
                </p>
                {tag && (
                  <p className="mt-1 text-xs text-muted-foreground">
                    Tag payments{" "}
                    <code className="font-mono text-foreground">{tag}</code>
                  </p>
                )}
                <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2">
                  <span className="text-xs font-medium text-muted-foreground">
                    Each owner's part
                  </span>
                  {owners.map((o) => (
                    <span key={o.id} className="flex items-center gap-2">
                      <PersonBadge
                        name={o.name}
                        accentColor={getPersonColor(o.id)}
                        size="xs"
                      />
                      <span className="text-sm tabular-nums">
                        {formatCurrency(ownerAmount(loan.owner_parts, o.id))}
                      </span>
                    </span>
                  ))}
                </div>
                {!example && (
                  <>
                    <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-border-muted pt-3">
                      <Button
                        variant="secondary"
                        size="sm"
                        aria-label={`Update statement for ${loan.name}`}
                        onClick={() => setAction({ kind: "statement", loan })}
                      >
                        Update statement
                      </Button>
                      <Button
                        variant="secondary"
                        size="sm"
                        aria-label={`Replace ${loan.name} at refinance`}
                        onClick={() => setForm(loan)}
                      >
                        Replace at refinance
                      </Button>
                      <Button
                        variant="secondary"
                        size="sm"
                        aria-label={`Close ${loan.name}`}
                        onClick={() => setAction({ kind: "close", loan })}
                      >
                        Close loan
                      </Button>
                      <Button
                        variant="secondary"
                        size="sm"
                        aria-label={`Delete ${loan.name}`}
                        onClick={() => setAction({ kind: "delete", loan })}
                      >
                        Delete loan
                      </Button>
                    </div>
                    <div className="mt-3">
                      <AddPaymentsControl loan={loan} />
                    </div>
                  </>
                )}
              </div>
            );
          })}
        </div>
      )}
      <PastLoans pastLoans={pastLoans} loanName={loanName} />
      <LoanDialog
        open={form !== null}
        replacing={
          form === null || form === "new"
            ? null
            : { loan: form, record: records.find((r) => r.id === form.id) }
        }
        onClose={() => setForm(null)}
      />
      <LoanActionDialog
        action={action?.kind ?? null}
        loan={action?.loan ?? null}
        onClose={() => setAction(null)}
      />
    </Section>
  );
}
