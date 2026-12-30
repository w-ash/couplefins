import { ArrowRight, Eye, Minus } from "lucide-react";
import { type ReactNode, useState } from "react";
import type {
  ChangedTransactionResponse,
  PreviewTransactionResponse,
} from "@/api/generated/model";
import { Banner } from "@/components/Banner";
import { DisclosureButton } from "@/components/ExpandChevron";
import { Section } from "@/components/Section";
import { cn } from "@/lib/cn";
import {
  amountColorClass,
  dotted,
  formatCurrency,
  formatDate,
  formatSplit,
  plural,
} from "@/lib/format";
import {
  amountCellClass,
  amountHeaderCellClass,
  cellClass,
  headerCellClass,
  tableHeaderRowClass,
} from "@/lib/layout";
import {
  type PreviewScopeInput,
  type PreviewScopeKind,
  previewScopeKind,
} from "@/lib/transaction-filters";

const PREVIEW_LIMIT = 5;

/** The partner a spotted row is paid back by, and the colour of their badge. */
interface Partner {
  name: string;
  accent: string;
}

/** "6 household, 1 joint": how many rows of each kind, leaving out the kinds with none. */
export function typeBreakdown(transactions: PreviewScopeInput[]): string {
  const counts: Record<PreviewScopeKind, number> = {
    household: 0,
    personal: 0,
    spotted: 0,
    joint: 0,
  };
  for (const tx of transactions) counts[previewScopeKind(tx)]++;
  return Object.entries(counts)
    .filter(([, n]) => n > 0)
    .map(([kind, n]) => `${n} ${kind}`)
    .join(", ");
}

export function AdjustmentSkippedNote({
  count,
  className,
}: {
  count: number;
  className?: string;
}) {
  if (count <= 0) return null;
  return (
    <p className={cn("text-xs text-muted-foreground", className)}>
      {plural("adjustment row", count)} skipped (re-imported couplefins
      adjustments)
    </p>
  );
}

/** Rows tagged `joint` in a transfer or income category, which would count nowhere. */
export function UncountedAdvancesWarning({
  rows,
}: {
  rows: PreviewTransactionResponse[];
}) {
  if (rows.length === 0) return null;
  return (
    <Banner
      tone="warning"
      role="status"
      title={`${plural("joint purchase", rows.length)} won't count as spending`}
    >
      <p>
        {rows.length === 1 ? "Its category is" : "Their categories are"} a
        transfer or income. Give each one a spending category in Monarch and
        export again.
      </p>
      <ul className="mt-2 space-y-1">
        {rows.map((tx, i) => (
          // biome-ignore lint/suspicious/noArrayIndexKey: static preview rows, never reordered
          <li key={i}>
            {dotted(
              formatDate(tx.date),
              tx.merchant,
              formatCurrency(tx.amount),
              tx.category,
            )}
          </li>
        ))}
      </ul>
    </Banner>
  );
}

const SCOPE_BADGE_CLASSES: Record<
  Exclude<PreviewScopeKind, "spotted">,
  string
> = {
  household: "bg-primary-muted text-primary-muted-foreground",
  personal: "bg-muted/50 text-muted-foreground",
  joint: "bg-muted text-muted-foreground",
};

function ScopeBadge({
  tx,
  partner,
}: {
  tx: PreviewScopeInput;
  partner: Partner | null;
}) {
  const kind = previewScopeKind(tx);
  return (
    <span
      className={cn(
        "inline-block rounded-full px-2 py-0.5 text-xs font-medium",
        kind === "spotted" ? partner?.accent : SCOPE_BADGE_CLASSES[kind],
      )}
    >
      {kind === "spotted"
        ? `Spotted → ${partner?.name ?? "partner"}`
        : kind[0].toUpperCase() + kind.slice(1)}
    </span>
  );
}

/** A row's merchant, date and amount on one line, then any detail. */
function TxHeadline({
  tx,
  children,
}: {
  tx: Pick<PreviewTransactionResponse, "merchant" | "date" | "amount">;
  children?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
      <span className="font-medium text-foreground">{tx.merchant}</span>
      <span className="text-muted-foreground tabular-nums">
        {formatDate(tx.date)}
      </span>
      <span className={cn("ml-auto tabular-nums", amountColorClass(tx.amount))}>
        {formatCurrency(tx.amount)}
      </span>
      {children}
    </div>
  );
}

function splitText(tx: PreviewTransactionResponse): string | null {
  return tx.payer_percentage < 100 && !tx.is_joint
    ? formatSplit(tx.payer_percentage)
    : null;
}

/** The rows this file adds, the first few until asked for the rest: a card per row on phones, a table from `sm` up. */
export function NewRowsCard({
  rows,
  unchangedCount,
  partner,
}: {
  rows: PreviewTransactionResponse[];
  unchangedCount: number;
  partner: Partner | null;
}) {
  const [showAll, setShowAll] = useState(false);
  const hidden = rows.length - PREVIEW_LIMIT;
  const visible = showAll ? rows : rows.slice(0, PREVIEW_LIMIT);
  const breakdown = typeBreakdown(rows);
  return (
    <Section icon={Eye} title="Preview">
      <p className="mb-1 text-sm text-muted-foreground">
        {plural("new transaction", rows.length)}
        {unchangedCount > 0 && `, ${unchangedCount} unchanged`}
      </p>
      {breakdown && (
        <p className="mb-4 text-xs text-muted-foreground">{breakdown}</p>
      )}

      <ul className="space-y-3 sm:hidden">
        {visible.map((tx, i) => (
          <li
            // biome-ignore lint/suspicious/noArrayIndexKey: static preview rows, never reordered
            key={i}
            className="rounded-lg border border-border-muted p-3"
          >
            <TxHeadline tx={tx} />
            <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
              <span>{tx.category}</span>
              <ScopeBadge tx={tx} partner={partner} />
              <span className="tabular-nums">{splitText(tx)}</span>
            </div>
          </li>
        ))}
      </ul>

      <div className="hidden overflow-x-auto sm:block">
        <table className="w-full text-sm">
          <thead>
            <tr className={tableHeaderRowClass}>
              <th className={headerCellClass}>Date</th>
              <th className={headerCellClass}>Merchant</th>
              <th className={headerCellClass}>Category</th>
              <th className={amountHeaderCellClass}>Amount</th>
              <th className={headerCellClass}>Scope</th>
              <th className={headerCellClass}>Split</th>
            </tr>
          </thead>
          <tbody>
            {visible.map((tx, i) => (
              <tr
                // biome-ignore lint/suspicious/noArrayIndexKey: static preview rows, never reordered
                key={i}
                className="border-b border-border-muted"
              >
                <td
                  className={cn(
                    cellClass,
                    "text-muted-foreground tabular-nums",
                  )}
                >
                  {formatDate(tx.date)}
                </td>
                <td className={cn(cellClass, "text-foreground")}>
                  {tx.merchant}
                </td>
                <td className={cn(cellClass, "text-muted-foreground")}>
                  {tx.category}
                </td>
                <td
                  className={cn(amountCellClass, amountColorClass(tx.amount))}
                >
                  {formatCurrency(tx.amount)}
                </td>
                <td className={cellClass}>
                  <ScopeBadge tx={tx} partner={partner} />
                </td>
                <td
                  className={cn(
                    cellClass,
                    "text-muted-foreground tabular-nums",
                  )}
                >
                  {splitText(tx) ?? (
                    <Minus className="size-4 text-icon-muted" />
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {hidden > 0 && (
        <DisclosureButton
          expanded={showAll}
          onToggle={() => setShowAll(!showAll)}
          className="mx-auto mt-3 w-fit"
        >
          {showAll ? "Show fewer" : `Show ${hidden} more`}
        </DisclosureButton>
      )}
    </Section>
  );
}

/** The changed rows, each with its field changes and a box to accept it. */
export function ReviewCard({
  changes,
  accepted,
  onToggle,
}: {
  changes: ChangedTransactionResponse[];
  accepted: Set<string>;
  onToggle: (id: string) => void;
}) {
  return (
    <Section icon={Eye} title="Review Changes">
      <div className="space-y-3">
        {changes.map((ct) => (
          <label
            key={ct.existing_id}
            className="flex cursor-pointer items-start gap-3 rounded-lg border border-border-muted p-4 transition-colors hover:bg-muted/50"
          >
            <input
              type="checkbox"
              checked={accepted.has(ct.existing_id)}
              onChange={() => onToggle(ct.existing_id)}
              className="mt-0.5 size-4 rounded border-input accent-primary"
            />
            <div className="min-w-0 flex-1">
              <TxHeadline tx={ct.incoming} />
              <div className="mt-1.5 space-y-1">
                {ct.diffs.map((d) => (
                  <div
                    key={d.field_name}
                    className="flex flex-wrap gap-2 text-xs text-muted-foreground"
                  >
                    <span className="min-w-[5rem] font-medium">
                      {d.field_name}:
                    </span>
                    <span className="text-negative/70 line-through">
                      {d.old_value || "(empty)"}
                    </span>
                    <ArrowRight className="size-3 shrink-0" />
                    <span className="text-positive">
                      {d.new_value || "(empty)"}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </label>
        ))}
      </div>
    </Section>
  );
}

/** Rows imported before that this file no longer has, every one listed, since confirming deletes them. */
export function RemovedCard({
  removed,
}: {
  removed: PreviewTransactionResponse[];
}) {
  return (
    <Section icon={Minus} title="No Longer in CSV">
      <p className="mb-4 text-sm text-muted-foreground">
        {plural("previously imported transaction", removed.length)} missing from
        this file — confirming will remove{" "}
        {removed.length === 1 ? "it" : "them"}.
      </p>
      <ul className="space-y-2">
        {removed.map((tx, i) => (
          <li
            // biome-ignore lint/suspicious/noArrayIndexKey: static preview rows, never reordered
            key={i}
            className="rounded-lg border border-border-muted p-3"
          >
            <TxHeadline tx={tx} />
          </li>
        ))}
      </ul>
    </Section>
  );
}
