import {
  Check,
  ChevronDown,
  ChevronUp,
  HandCoins,
  MessageCircleQuestion,
  Pencil,
  StickyNote,
} from "lucide-react";
import { type ReactNode, useMemo, useRef, useState } from "react";
import type { TransactionResponse } from "@/api/generated/model";
import { Button } from "@/components/Button";
import { GroupKindPill, JointPill } from "@/components/GroupKindPill";
import { InlineSuccess } from "@/components/InlineSuccess";
import { PersonBadge } from "@/components/PersonBadge";
import { Section } from "@/components/Section";
import { BulkEditToolbar } from "@/components/transactions/BulkEditToolbar";
import { TransactionEditor } from "@/components/transactions/TransactionEditor";
import type { TransactionLookups } from "@/components/transactions/useTransactionLookups";
import { useSetToggle } from "@/hooks/useSetToggle";
import { useTemporary } from "@/hooks/useTemporary";
import { cn } from "@/lib/cn";
import {
  amountColorClass,
  formatCurrency,
  formatDate,
  formatSplit,
} from "@/lib/format";
import {
  amountCellClass,
  amountHeaderCellClass,
  cellClass,
  headerCellClass,
  tableHeaderRowClass,
  wideOnlyClass,
} from "@/lib/layout";
import {
  cycleSortState,
  hasDiscussTag,
  type SortField,
  type SortState,
} from "@/lib/transaction-filters";

const checkboxCellClass = cn(cellClass, "w-8 align-middle");
const checkboxTouchTarget =
  "flex min-h-11 min-w-8 items-center justify-center sm:min-h-0 sm:min-w-0";

function Checkbox({
  checked,
  onChange,
  label,
}: {
  checked: boolean;
  onChange: () => void;
  label: string;
}) {
  return (
    <div className={checkboxTouchTarget}>
      <input
        type="checkbox"
        aria-label={label}
        checked={checked}
        onChange={onChange}
        onClick={(e) => e.stopPropagation()}
        className="size-4 accent-primary"
      />
    </div>
  );
}

function SortableHeader({
  field,
  sort,
  onSort,
  className,
  children,
}: {
  field: SortField;
  sort: SortState;
  onSort: (s: SortState) => void;
  className: string;
  children: ReactNode;
}) {
  const active = sort.field === field;
  const Arrow = sort.dir === "asc" ? ChevronUp : ChevronDown;
  return (
    <th
      className={cn(className, "whitespace-nowrap select-none")}
      aria-sort={
        active ? (sort.dir === "asc" ? "ascending" : "descending") : "none"
      }
    >
      <button
        type="button"
        onClick={() => onSort(cycleSortState(sort, field))}
        className="inline-flex items-center font-medium transition-colors hover:text-foreground focus-visible:underline focus-visible:outline-none"
      >
        {children}
        {active && <Arrow className="ml-0.5 inline size-3.5" />}
      </button>
    </th>
  );
}

/**
 * The period's rows, sortable by column. A row opens its editor on click; Bulk Edit
 * selects rows and edits them together. On phones, where the payer and split columns
 * are hidden, each row shows them under the merchant.
 */
export function TransactionTable({
  transactions,
  lookups,
  isFinalized,
  sort,
  onSort,
}: {
  transactions: TransactionResponse[];
  lookups: TransactionLookups;
  isFinalized: boolean;
  sort: SortState;
  onSort: (s: SortState) => void;
}) {
  const { persons } = lookups;
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [savedId, setSavedId] = useTemporary<string | null>(null);
  const [bulkMode, setBulkMode] = useState(false);
  const { selected, toggle, setAll, clear } = useSetToggle();
  const exitBulkMode = () => {
    setBulkMode(false);
    clear();
  };
  const [bulkResult, setBulkResult] = useTemporary<string | null>(
    null,
    2000,
    exitBulkMode,
  );

  const selectedRows = useMemo(
    () => transactions.filter((tx) => selected.has(tx.id)),
    [transactions, selected],
  );
  const selectedTagCounts = useMemo(() => {
    const counts = new Map<string, number>();
    for (const tx of selectedRows)
      for (const tag of tx.tags) counts.set(tag, (counts.get(tag) ?? 0) + 1);
    return counts;
  }, [selectedRows]);

  if (transactions.length === 0) return null;

  const allSelected = selected.size === transactions.length;
  const colCount = 7 + persons.length + (bulkMode ? 1 : 0);
  const sortProps = { sort, onSort };

  return (
    <Section
      title="Transactions"
      action={
        !isFinalized &&
        !bulkMode && (
          <Button
            variant="secondary"
            size="sm"
            icon={<Pencil className="size-3.5" />}
            onClick={() => setBulkMode(true)}
          >
            Bulk Edit
          </Button>
        )
      }
    >
      {bulkMode && (
        <div className="mb-4">
          {bulkResult ? (
            <InlineSuccess>{bulkResult}</InlineSuccess>
          ) : (
            <BulkEditToolbar
              selectedIds={selected}
              totalCount={transactions.length}
              selectedTagCounts={selectedTagCounts}
              allJoint={
                selectedRows.length > 0 && selectedRows.every((t) => t.is_joint)
              }
              lookups={lookups}
              onDone={setBulkResult}
              onCancel={exitBulkMode}
            />
          )}
        </div>
      )}

      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className={tableHeaderRowClass}>
              {bulkMode && (
                <th className={checkboxCellClass}>
                  <Checkbox
                    label="Select all"
                    checked={allSelected}
                    onChange={() =>
                      allSelected
                        ? clear()
                        : setAll(transactions.map((tx) => tx.id))
                    }
                  />
                </th>
              )}
              <SortableHeader
                field="date"
                className={headerCellClass}
                {...sortProps}
              >
                Date
              </SortableHeader>
              <SortableHeader
                field="merchant"
                className={headerCellClass}
                {...sortProps}
              >
                Merchant
              </SortableHeader>
              <th className={cn(headerCellClass, wideOnlyClass)}>Category</th>
              <SortableHeader
                field="group"
                className={cn(headerCellClass, "hidden xl:table-cell")}
                {...sortProps}
              >
                Group
              </SortableHeader>
              <th
                className={cn(
                  headerCellClass,
                  "hidden whitespace-nowrap sm:table-cell",
                )}
              >
                Paid by
              </th>
              <SortableHeader
                field="amount"
                className={amountHeaderCellClass}
                {...sortProps}
              >
                Amount
              </SortableHeader>
              <th
                className={cn(amountHeaderCellClass, wideOnlyClass)}
                title="How the expense is divided between you"
              >
                Split
              </th>
              {persons.map((p) => (
                <th
                  key={p.id}
                  className={cn(amountHeaderCellClass, wideOnlyClass)}
                >
                  {p.name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {transactions.map((tx) => {
              const isExpanded = expandedId === tx.id;
              return (
                <TransactionRow
                  key={tx.id}
                  tx={tx}
                  lookups={lookups}
                  isExpanded={isExpanded}
                  isSaved={savedId === tx.id}
                  canEdit={!isFinalized && !bulkMode}
                  selection={
                    bulkMode
                      ? {
                          checked: selected.has(tx.id),
                          toggle: () => toggle(tx.id),
                        }
                      : null
                  }
                  colCount={colCount}
                  onToggleExpand={() =>
                    setExpandedId(isExpanded ? null : tx.id)
                  }
                  onSaved={() => {
                    setSavedId(tx.id);
                    setExpandedId(null);
                  }}
                  onCancel={() => setExpandedId(null)}
                />
              );
            })}
          </tbody>
        </table>
      </div>
    </Section>
  );
}

/** Who paid: the payer's badge, or the joint mark for a joint-account row. */
function PayerBadge({
  tx,
  lookups,
}: {
  tx: TransactionResponse;
  lookups: TransactionLookups;
}) {
  if (tx.is_joint) return <JointPill />;
  const payerId = tx.payer_person_id ?? "";
  return (
    <PersonBadge
      name={lookups.personNames.get(payerId) ?? "Unknown"}
      accentColor={lookups.getPersonColor(payerId)}
      size="xs"
    />
  );
}

function TransactionRow({
  tx,
  lookups,
  isExpanded,
  isSaved,
  canEdit,
  selection,
  colCount,
  onToggleExpand,
  onSaved,
  onCancel,
}: {
  tx: TransactionResponse;
  lookups: TransactionLookups;
  isExpanded: boolean;
  isSaved: boolean;
  canEdit: boolean;
  /** The row's checkbox in bulk mode; null outside it. */
  selection: { checked: boolean; toggle: () => void } | null;
  colCount: number;
  onToggleExpand: () => void;
  onSaved: () => void;
  onCancel: () => void;
}) {
  const strike = tx.is_excluded && "line-through";
  const hasPayerSplit = !tx.is_joint && !tx.is_advance;
  const split = hasPayerSplit ? formatSplit(tx.payer_percentage) : "—";
  const depositor =
    tx.depositor_person_id && lookups.personNames.get(tx.depositor_person_id);
  // One tint at a time: a fresh save, then the open editor, then a settlement leg.
  // An excluded row already reads as muted, so it gets no settlement tint.
  const toggle = useRef<HTMLButtonElement>(null);
  const closeEditor = (close: () => void) => () => {
    close();
    toggle.current?.focus();
  };
  const rowTint = isSaved
    ? "bg-positive/10"
    : isExpanded
      ? "bg-muted/30"
      : tx.is_settlement && !tx.is_excluded && "bg-primary/5";
  return (
    <>
      <tr
        className={cn(
          "border-b border-border-muted transition-colors duration-150",
          canEdit && "cursor-pointer hover:bg-muted/50",
          rowTint,
          tx.is_excluded && "opacity-50",
        )}
        onClick={canEdit ? onToggleExpand : undefined}
      >
        {selection && (
          <td className={checkboxCellClass}>
            <Checkbox
              label={`Select ${tx.merchant}`}
              checked={selection.checked}
              onChange={selection.toggle}
            />
          </td>
        )}
        <td
          className={cn(
            cellClass,
            "text-muted-foreground tabular-nums",
            strike,
          )}
        >
          {formatDate(tx.date)}
        </td>
        <td className={cn(cellClass, "text-foreground", strike)}>
          <span className="flex items-center gap-1.5">
            {canEdit ? (
              // The row's click opens the editor; the button lets a keyboard reach it.
              <button
                ref={toggle}
                type="button"
                aria-expanded={isExpanded}
                className="rounded-sm text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                {tx.merchant}
              </button>
            ) : (
              tx.merchant
            )}
            {isSaved && <Check className="size-3.5 text-positive" />}
            {tx.notes && (
              <span title={tx.notes.slice(0, 80)} className="shrink-0">
                <StickyNote
                  className="size-3.5 text-muted-foreground"
                  aria-label="Has notes"
                />
              </span>
            )}
            {hasDiscussTag(tx) && (
              <MessageCircleQuestion
                className="size-3.5 shrink-0 text-warning"
                aria-label="Flagged for discussion"
              />
            )}
            {tx.is_settlement && (
              <HandCoins
                className="size-3.5 shrink-0 text-primary"
                aria-label="Linked settlement payment"
              />
            )}
            {tx.is_transfer && <GroupKindPill kind="transfer" />}
            {tx.is_income && <GroupKindPill kind="income" />}
          </span>
          <span className="mt-1 flex items-center gap-1.5 text-xs text-muted-foreground sm:hidden">
            <PayerBadge tx={tx} lookups={lookups} />
            {hasPayerSplit && <span className="tabular-nums">{split}</span>}
          </span>
        </td>
        <td
          className={cn(
            cellClass,
            "hidden text-muted-foreground sm:table-cell",
            strike,
          )}
        >
          {tx.category}
        </td>
        <td
          className={cn(
            cellClass,
            "hidden text-muted-foreground xl:table-cell",
          )}
        >
          {lookups.groupOf.get(tx.category) ?? "Uncategorized"}
        </td>
        <td className={cn(cellClass, wideOnlyClass)}>
          {tx.is_joint ? (
            <span className="flex flex-col items-start gap-0.5">
              <span className="inline-flex items-center gap-1.5">
                <JointPill />
                <span className="text-muted-foreground">
                  Joint · {tx.account}
                </span>
              </span>
              {tx.amount > 0 && (
                <span className="text-xs text-muted-foreground">
                  {depositor ? `from ${depositor}` : "Unassigned deposit"}
                </span>
              )}
            </span>
          ) : (
            <span className="flex flex-col items-start gap-0.5">
              <PayerBadge tx={tx} lookups={lookups} />
              {tx.is_advance && (
                <span className="text-xs text-muted-foreground">
                  Joint account pays
                </span>
              )}
            </span>
          )}
        </td>
        <td className={cn(amountCellClass, amountColorClass(tx.amount))}>
          {formatCurrency(tx.amount)}
        </td>
        <td
          className={cn(
            amountCellClass,
            "hidden text-muted-foreground sm:table-cell",
          )}
        >
          {split}
        </td>
        {lookups.persons.map((p) => (
          <td
            key={p.id}
            className={cn(
              amountCellClass,
              "hidden text-muted-foreground sm:table-cell",
            )}
          >
            {formatCurrency(tx.share_amounts[p.id] ?? 0)}
          </td>
        ))}
      </tr>
      {isExpanded && (
        <tr className="border-b border-border-muted bg-muted/30">
          <td colSpan={colCount} className="px-6">
            <div className="editor-enter">
              <TransactionEditor
                tx={tx}
                lookups={lookups}
                onSaved={closeEditor(onSaved)}
                onCancel={closeEditor(onCancel)}
              />
            </div>
          </td>
        </tr>
      )}
    </>
  );
}
