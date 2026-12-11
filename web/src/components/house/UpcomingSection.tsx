import { AlertTriangle, Plus } from "lucide-react";
import { type ReactNode, useState } from "react";
import {
  useDeleteObligation,
  useListObligations,
  useMarkObligationPaid,
} from "@/api/generated/house/house";
import type {
  LoanResponse,
  ObligationResponse,
  ObligationStatus,
  PastLoanResponse,
} from "@/api/generated/model";
import { Button } from "@/components/Button";
import { ConfirmDialog } from "@/components/Dialog";
import { FormError } from "@/components/form";
import { MarkPaidDialog } from "@/components/house/MarkPaidDialog";
import {
  type EditingObligation,
  ObligationDialog,
} from "@/components/house/ObligationDialog";
import { Pill } from "@/components/Pill";
import { Section, SectionEmpty, SectionList } from "@/components/Section";
import { ToneBadge } from "@/components/ToneBadge";
import { dotted, formatCurrency, formatDate } from "@/lib/format";
import {
  detailsSummaryClass,
  OBLIGATION_KIND_LABELS,
  OBLIGATION_STATUS_LABELS,
} from "@/lib/house";
import { useSaved } from "@/lib/query-keys";
import type { Tone } from "@/lib/tone";

const STATUS_TONES: Record<ObligationStatus, Tone> = {
  due: "muted",
  late: "destructive",
  paid: "primary",
};

function StatusPill({ status }: { status: ObligationStatus }) {
  return (
    <ToneBadge tone={STATUS_TONES[status]}>
      {OBLIGATION_STATUS_LABELS[status]}
    </ToneBadge>
  );
}

function DeleteObligationDialog({
  obligation,
  onClose,
}: {
  obligation: ObligationResponse | null;
  onClose: () => void;
}) {
  const mutation = useDeleteObligation(useSaved("house", onClose));
  return (
    <ConfirmDialog
      open={obligation !== null}
      onClose={onClose}
      title="Delete obligation"
      confirmLabel="Delete obligation"
      tone="destructive"
      mutation={mutation}
      errorFallback="Failed to delete the obligation"
      onConfirm={() =>
        obligation && mutation.mutate({ obligationId: obligation.id })
      }
    >
      {obligation &&
        `${obligation.name}, ${formatCurrency(obligation.amount)} due ${formatDate(obligation.due)}.`}
    </ConfirmDialog>
  );
}

/** One obligation: what and when, its amount, then its actions. */
function ObligationRow({
  o,
  children,
}: {
  o: ObligationResponse;
  children?: ReactNode;
}) {
  return (
    <li className="flex flex-col gap-2 py-3 sm:flex-row sm:items-start sm:gap-4">
      <div className="flex min-w-0 flex-1 items-start justify-between gap-3 text-sm">
        <div className="min-w-0 space-y-1">
          <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span className="font-medium text-foreground">{o.name}</span>
            <span className="text-xs text-muted-foreground">
              {OBLIGATION_KIND_LABELS[o.kind]}
            </span>
            {o.is_estimate && <Pill>estimate</Pill>}
            <StatusPill status={o.status} />
          </p>
          <p className="text-xs text-muted-foreground">
            {dotted(
              `Due ${formatDate(o.due)}`,
              o.late_after && `late after ${formatDate(o.late_after)}`,
              o.pays_from && `paid from ${o.pays_from}`,
            )}
          </p>
        </div>
        <div className="shrink-0 text-right">
          <p className="font-medium tabular-nums">{formatCurrency(o.amount)}</p>
          {o.shortfall != null && (
            <p className="mt-0.5 flex items-center justify-end gap-1 text-xs font-medium text-warning-muted-foreground">
              <AlertTriangle className="size-3.5" aria-hidden />
              Short by {formatCurrency(o.shortfall)}
            </p>
          )}
        </div>
      </div>
      {children && <div className="flex flex-wrap gap-2">{children}</div>}
    </li>
  );
}

function RecentlyPaid({
  paid,
  onUnmark,
  unmarking,
  error,
  example,
}: {
  paid: ObligationResponse[];
  onUnmark: (o: ObligationResponse) => void;
  unmarking: boolean;
  error: unknown;
  example: boolean;
}) {
  if (paid.length === 0) return null;
  return (
    <details className="mt-4" open={paid.length <= 3}>
      <summary className={detailsSummaryClass}>
        Recently paid ({paid.length})
      </summary>
      <SectionList className="mt-2">
        {paid.map((o) => (
          <ObligationRow key={o.id} o={o}>
            {!example && (
              <Button
                variant="secondary"
                size="sm"
                disabled={unmarking}
                aria-label={`Unmark ${o.name}`}
                onClick={() => onUnmark(o)}
              >
                Unmark
              </Button>
            )}
          </ObligationRow>
        ))}
      </SectionList>
      <FormError error={error} fallback="Failed to unmark" />
    </details>
  );
}

export function UpcomingSection({
  upcoming,
  recentPaid,
  loans,
  pastLoans,
  example,
}: {
  example: boolean;
  pastLoans: PastLoanResponse[];
  upcoming: ObligationResponse[];
  recentPaid: ObligationResponse[];
  loans: LoanResponse[];
}) {
  const { data: records = [] } = useListObligations();
  const [form, setForm] = useState<EditingObligation | "new" | null>(null);
  const [marking, setMarking] = useState<ObligationResponse | null>(null);
  const [deleting, setDeleting] = useState<ObligationResponse | null>(null);
  const unmark = useMarkObligationPaid(useSaved("house"));

  return (
    <Section
      example={example}
      id="house-upcoming"
      title="Upcoming"
      description="Obligations coming due and the bucket that pays each."
      action={
        <Button
          variant="secondary"
          icon={<Plus className="size-4" />}
          onClick={() => setForm("new")}
        >
          Record an obligation
        </Button>
      }
    >
      {upcoming.length === 0 ? (
        <SectionEmpty>Nothing coming due.</SectionEmpty>
      ) : (
        <SectionList>
          {upcoming.map((o) => (
            <ObligationRow key={o.id} o={o}>
              {!example && (
                <>
                  <Button
                    variant="secondary"
                    size="sm"
                    aria-label={`Mark ${o.name} paid`}
                    onClick={() => setMarking(o)}
                  >
                    Mark paid
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    aria-label={`Edit ${o.name}`}
                    onClick={() =>
                      setForm({
                        obligation: o,
                        record: records.find((r) => r.id === o.id),
                      })
                    }
                  >
                    Edit
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    aria-label={`Delete ${o.name}`}
                    onClick={() => setDeleting(o)}
                  >
                    Delete
                  </Button>
                </>
              )}
            </ObligationRow>
          ))}
        </SectionList>
      )}
      <RecentlyPaid
        paid={recentPaid}
        unmarking={unmark.isPending}
        error={unmark.error}
        example={example}
        onUnmark={(o) =>
          unmark.mutate({ obligationId: o.id, data: { transaction_id: null } })
        }
      />
      <ObligationDialog
        open={form !== null}
        editing={form === "new" ? null : form}
        // An obligation being edited may belong to a loan since closed.
        loans={form === "new" ? loans : [...loans, ...pastLoans]}
        onClose={() => setForm(null)}
      />
      <MarkPaidDialog obligation={marking} onClose={() => setMarking(null)} />
      <DeleteObligationDialog
        obligation={deleting}
        onClose={() => setDeleting(null)}
      />
    </Section>
  );
}
