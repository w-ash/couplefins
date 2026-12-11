import { Link2, Trash2 } from "lucide-react";
import { useState } from "react";
import type {
  LedgerSettlementResponse,
  MonthReference,
  SettlementPortionResponse,
} from "@/api/generated/model";
import { useDeleteSettlement } from "@/api/generated/settlements/settlements";
import { ExpandChevron } from "@/components/ExpandChevron";
import { FormError } from "@/components/form";
import { IconButton } from "@/components/IconButton";
import { Pill } from "@/components/Pill";
import { Section } from "@/components/Section";
import { PosthocLinkDialog } from "@/components/settle/PosthocLinkDialog";
import { type People, Person } from "@/components/settle/people";
import { cn } from "@/lib/cn";
import {
  dotted,
  formatCurrency,
  formatShortDate,
  plural,
  SHORT_MONTHS,
} from "@/lib/format";
import {
  amountCellClass,
  amountHeaderCellClass,
  cellClass,
  headerCellClass,
  tableHeaderRowClass,
} from "@/lib/layout";
import { formatPortionPeriod } from "@/lib/ledger";
import { useSaved } from "@/lib/query-keys";

// One line per portion: "$500.00 → Jan", or "$100.00 ← Feb" for a month the
// payment took value back from. Shown only when expanded — a lone portion
// always equals the settlement amount, which the Amount column already states.
function PortionBreakdown({
  portions,
  viewYear,
}: {
  portions: SettlementPortionResponse[];
  viewYear: number;
}) {
  return (
    <ul className="space-y-0.5 tabular-nums">
      {portions.map((p) => (
        <li key={`${p.year}-${p.month}`}>
          {formatCurrency(Math.abs(p.amount))} {p.amount < 0 ? "←" : "→"}{" "}
          {SHORT_MONTHS[p.month - 1]}
          {p.year === viewYear ? "" : ` ${p.year}`}
        </li>
      ))}
    </ul>
  );
}

// A pair of rows: the settlement, and its detail when expanded.
function SettlementRow({
  settlement: s,
  year,
  people,
  onDelete,
  isDeleting,
  onOpenLinkDialog,
  isExpanded,
  onToggleExpand,
}: {
  settlement: LedgerSettlementResponse;
  year: number;
  people: People;
  onDelete: () => void;
  isDeleting: boolean;
  onOpenLinkDialog: () => void;
  isExpanded: boolean;
  onToggleExpand: () => void;
}) {
  const fromName = people.getPersonName(s.from_person_id);
  const portions = s.portions ?? [];
  const period = formatPortionPeriod(portions, year);
  const linkCount = s.linked_transactions?.length ?? 0;
  // A lone portion needs no breakdown; notes are the other thing worth a look.
  const hasDetail = portions.length > 1 || s.notes !== "";

  return [
    <tr
      key="settlement"
      className="border-b border-border-muted transition-colors hover:bg-muted/50"
    >
      <td className={cn(cellClass, "whitespace-nowrap")}>
        {hasDetail ? (
          <button
            type="button"
            onClick={onToggleExpand}
            aria-expanded={isExpanded}
            className="flex min-h-11 items-center gap-1.5 rounded-md text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring sm:min-h-0"
          >
            <ExpandChevron expanded={isExpanded} />
            {period}
          </button>
        ) : (
          <span className="ml-5">{period}</span>
        )}
        {/* Phones drop the payer and date columns; the row says them here. */}
        <p className="ml-5 text-xs text-muted-foreground capitalize sm:hidden">
          {dotted(
            s.is_waived ? "Waived" : fromName,
            formatShortDate(s.settled_at),
            s.method,
          )}
        </p>
      </td>
      <td className={cn(cellClass, "hidden sm:table-cell")}>
        {s.is_waived ? (
          <Pill>Waived</Pill>
        ) : (
          <Person people={people} id={s.from_person_id} />
        )}
      </td>
      <td
        className={cn(
          cellClass,
          "hidden whitespace-nowrap text-muted-foreground sm:table-cell",
        )}
      >
        {formatShortDate(s.settled_at)}
        {s.method && <span className="capitalize"> · {s.method}</span>}
      </td>
      <td className={cn(amountCellClass, "whitespace-nowrap")}>
        {formatCurrency(s.amount)}
      </td>
      <td className={cellClass}>
        <div className="flex items-center justify-end gap-1">
          {!s.is_waived && (
            <button
              type="button"
              onClick={onOpenLinkDialog}
              className="inline-flex min-h-11 items-center gap-1 rounded-md px-1.5 text-xs sm:min-h-8 text-primary transition-colors hover:bg-primary/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              aria-label={
                linkCount > 0
                  ? `View ${plural("linked transaction", linkCount)}`
                  : `Link a bank transaction to ${fromName} payment of ${formatCurrency(s.amount)}`
              }
            >
              <Link2 className="size-3.5" />
              {linkCount > 0 ? linkCount : "Link"}
            </button>
          )}
          <IconButton
            label={
              s.is_waived
                ? "Delete waiver"
                : `Delete ${fromName} payment of ${formatCurrency(s.amount)}`
            }
            icon={Trash2}
            tone="destructive"
            pending={isDeleting}
            onClick={onDelete}
          />
        </div>
      </td>
    </tr>,
    hasDetail && isExpanded && (
      <tr key="detail" className="border-b border-border-muted bg-muted/30">
        <td colSpan={5} className="py-2 pl-5">
          <div className="editor-enter space-y-1 text-xs text-muted-foreground">
            {portions.length > 1 && (
              <PortionBreakdown portions={portions} viewYear={year} />
            )}
            {s.notes && <p>{s.notes}</p>}
          </div>
        </td>
      </tr>
    ),
  ];
}

/** Every payment and waiver whose portions touch the year, oldest first. */
export function SettlementHistory({
  settlements,
  year,
  persons,
  people,
  latestTransactionMonth,
}: {
  // Already scoped to `year` by the caller.
  settlements: LedgerSettlementResponse[];
  year: number;
  persons: Array<{ id: string; name: string }>;
  people: People;
  latestTransactionMonth: MonthReference | null;
}) {
  const [linkingId, setLinkingId] = useState<string | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const deletion = useDeleteSettlement(useSaved("settlements"));

  if (settlements.length === 0) return null;

  // Read live, so the dialog lists links as they land.
  const linking = settlements.find((s) => s.id === linkingId);

  const oldestFirst = [...settlements].sort((a, b) =>
    a.settled_at.localeCompare(b.settled_at),
  );

  return (
    <Section
      id="settlement-history"
      title="Settlement History"
      description={`Every payment and waiver covering ${year}, oldest first`}
    >
      <div className="overflow-x-auto">
        <table
          aria-labelledby="settlement-history"
          className="w-full border-spacing-0 text-sm"
        >
          <thead>
            <tr className={tableHeaderRowClass}>
              <th className={cn(headerCellClass, "whitespace-nowrap")}>
                Period
              </th>
              <th className={cn(headerCellClass, "hidden sm:table-cell")}>
                Payer
              </th>
              <th
                className={cn(
                  headerCellClass,
                  "hidden whitespace-nowrap sm:table-cell",
                )}
              >
                Paid
              </th>
              <th className={amountHeaderCellClass}>Amount</th>
              <th className={cellClass}>
                <span className="sr-only">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {oldestFirst.map((s) => (
              <SettlementRow
                key={s.id}
                settlement={s}
                year={year}
                people={people}
                onDelete={() => deletion.mutate({ settlementId: s.id })}
                isDeleting={
                  deletion.isPending &&
                  deletion.variables?.settlementId === s.id
                }
                onOpenLinkDialog={() => setLinkingId(s.id)}
                isExpanded={expandedId === s.id}
                onToggleExpand={() =>
                  setExpandedId(expandedId === s.id ? null : s.id)
                }
              />
            ))}
          </tbody>
        </table>
      </div>
      <FormError
        error={deletion.error}
        fallback="Failed to delete settlement"
      />

      {linking && (
        <PosthocLinkDialog
          onClose={() => setLinkingId(null)}
          settlement={linking}
          persons={persons}
          people={people}
          latestTransactionMonth={latestTransactionMonth}
        />
      )}
    </Section>
  );
}
