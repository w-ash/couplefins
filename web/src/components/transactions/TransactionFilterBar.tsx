import {
  ChevronDown,
  HandCoins,
  Landmark,
  MessageCircleQuestion,
  Search,
  StickyNote,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import type { CategoryGroupResponse } from "@/api/generated/model";
import { Button } from "@/components/Button";
import { RemovableChip } from "@/components/Combobox";
import { ResponsivePopover } from "@/components/ResponsivePopover";
import { SegmentedControl } from "@/components/SegmentedControl";
import { TransactionSearch } from "@/components/transactions/TransactionSearch";
import type { TransactionLookups } from "@/components/transactions/useTransactionLookups";
import { cn } from "@/lib/cn";
import { formatCurrency } from "@/lib/format";
import { inputSurfaceClass } from "@/lib/input-styles";
import {
  payerFilterEntries,
  payerFilterLabel,
  SCOPE_LABELS,
  type TransactionFilters,
  type TransactionScope,
} from "@/lib/transaction-filters";

function FilterButton({ label, count }: { label: string; count: number }) {
  return (
    <span className="inline-flex items-center gap-1.5 rounded-lg border border-input bg-card px-3 py-2.5 sm:py-1.5 text-sm text-secondary-foreground shadow-sm transition-colors hover:bg-muted">
      {label}
      {count > 0 && (
        <span className="inline-flex size-5 items-center justify-center rounded-full bg-primary text-[11px] font-medium text-primary-foreground">
          {count}
        </span>
      )}
      <ChevronDown className="size-3.5 text-muted-foreground" />
    </span>
  );
}

function PayerFilter({
  persons,
  activePayers,
  onChange,
}: {
  persons: Array<{ id: string; name: string }>;
  activePayers: string[];
  onChange: (payers: string[]) => void;
}) {
  const activeSet = useMemo(() => new Set(activePayers), [activePayers]);
  const entries = useMemo(() => payerFilterEntries(persons), [persons]);

  const toggle = useCallback(
    (id: string) => {
      const next = new Set(activeSet);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      if (next.size === entries.length) onChange([]);
      else onChange([...next]);
    },
    [activeSet, entries.length, onChange],
  );

  return (
    <ResponsivePopover
      trigger={<FilterButton label="Paid by" count={activePayers.length} />}
      title="Filter by payer"
    >
      {() => (
        <div className="p-1">
          {entries.map((p) => (
            <label
              key={p.id}
              className="flex cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-sm text-popover-foreground hover:bg-accent"
            >
              <input
                type="checkbox"
                checked={activeSet.has(p.id)}
                onChange={() => toggle(p.id)}
                className="accent-primary"
              />
              {p.name}
            </label>
          ))}
        </div>
      )}
    </ResponsivePopover>
  );
}

function CategoryFilter({
  groups,
  activeCategories,
  onChange,
}: {
  groups: CategoryGroupResponse[];
  activeCategories: string[];
  onChange: (categories: string[]) => void;
}) {
  const activeSet = useMemo(
    () => new Set(activeCategories),
    [activeCategories],
  );
  const [search, setSearch] = useState("");

  const toggleCategory = useCallback(
    (cat: string) => {
      const next = new Set(activeSet);
      if (next.has(cat)) next.delete(cat);
      else next.add(cat);
      onChange([...next]);
    },
    [activeSet, onChange],
  );

  const toggleGroup = useCallback(
    (group: CategoryGroupResponse) => {
      const cats = group.categories.map((c) => c.name);
      const allSelected = cats.every((c) => activeSet.has(c));
      const next = new Set(activeSet);
      for (const c of cats) {
        if (allSelected) next.delete(c);
        else next.add(c);
      }
      onChange([...next]);
    },
    [activeSet, onChange],
  );

  const q = search.toLowerCase();

  return (
    <ResponsivePopover
      trigger={
        <FilterButton label="Category" count={activeCategories.length} />
      }
      onClose={() => setSearch("")}
      title="Filter by category"
    >
      {() => (
        <div className="max-h-72 overflow-y-auto">
          <div className="sticky top-0 border-b border-border-muted bg-popover p-2">
            <div className="relative">
              <Search className="absolute left-2 top-1/2 size-3.5 -translate-y-1/2 text-muted-foreground" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Filter categories..."
                className={cn(inputSurfaceClass, "w-full py-1 pl-7 pr-2")}
              />
            </div>
          </div>
          <div className="p-1">
            {groups.map((group) => {
              const visibleCats = group.categories.filter((c) =>
                c.name.toLowerCase().includes(q),
              );
              if (
                visibleCats.length === 0 &&
                !group.name.toLowerCase().includes(q)
              )
                return null;
              const groupCats = group.categories.map((c) => c.name);
              const allSelected = groupCats.every((c) => activeSet.has(c));
              const someSelected =
                !allSelected && groupCats.some((c) => activeSet.has(c));

              return (
                <div key={group.id}>
                  <label className="flex cursor-pointer items-center gap-2 rounded-md px-2 py-1 text-sm font-medium text-popover-foreground hover:bg-accent">
                    <input
                      type="checkbox"
                      checked={allSelected}
                      ref={(el) => {
                        if (el) el.indeterminate = someSelected;
                      }}
                      onChange={() => toggleGroup(group)}
                      className="accent-primary"
                    />
                    {group.name}
                  </label>
                  {visibleCats.map((cat) => (
                    <label
                      key={cat.name}
                      className="flex cursor-pointer items-center gap-2 rounded-md py-0.5 pl-7 pr-2 text-sm text-popover-foreground hover:bg-accent"
                    >
                      <input
                        type="checkbox"
                        checked={activeSet.has(cat.name)}
                        onChange={() => toggleCategory(cat.name)}
                        className="accent-primary"
                      />
                      {cat.name}
                    </label>
                  ))}
                </div>
              );
            })}
          </div>
        </div>
      )}
    </ResponsivePopover>
  );
}

function TagFilter({
  availableTags,
  activeTags,
  onChange,
}: {
  availableTags: string[];
  activeTags: string[];
  onChange: (tags: string[]) => void;
}) {
  const activeSet = useMemo(() => new Set(activeTags), [activeTags]);

  const toggle = useCallback(
    (tag: string) => {
      const next = new Set(activeSet);
      if (next.has(tag)) next.delete(tag);
      else next.add(tag);
      onChange([...next]);
    },
    [activeSet, onChange],
  );

  if (availableTags.length === 0) return null;

  return (
    <ResponsivePopover
      trigger={<FilterButton label="Tags" count={activeTags.length} />}
      title="Filter by tag"
    >
      {() => (
        <div className="max-h-56 overflow-y-auto p-1">
          {availableTags.map((tag) => (
            <label
              key={tag}
              className="flex cursor-pointer items-center gap-2 rounded-md px-2 py-1 text-sm text-popover-foreground hover:bg-accent"
            >
              <input
                type="checkbox"
                checked={activeSet.has(tag)}
                onChange={() => toggle(tag)}
                className="accent-primary"
              />
              {tag}
            </label>
          ))}
        </div>
      )}
    </ResponsivePopover>
  );
}

function AmountRangeFilter({
  minAmount,
  maxAmount,
  onChange,
}: {
  minAmount: number | null;
  maxAmount: number | null;
  onChange: (min: number | null, max: number | null) => void;
}) {
  const [localMin, setLocalMin] = useState(
    minAmount != null ? String(minAmount) : "",
  );
  const [localMax, setLocalMax] = useState(
    maxAmount != null ? String(maxAmount) : "",
  );

  // Sync from parent
  useEffect(() => {
    setLocalMin(minAmount != null ? String(minAmount) : "");
    setLocalMax(maxAmount != null ? String(maxAmount) : "");
  }, [minAmount, maxAmount]);

  const apply = useCallback(() => {
    const min = localMin ? Number(localMin) : null;
    const max = localMax ? Number(localMax) : null;
    onChange(min, max);
  }, [localMin, localMax, onChange]);

  const active = minAmount != null || maxAmount != null;

  return (
    <ResponsivePopover
      trigger={<FilterButton label="Amount" count={active ? 1 : 0} />}
      title="Filter by amount"
    >
      {(close) => (
        <div className="w-52 p-3">
          <p className="mb-2 text-xs font-medium text-muted-foreground">
            Filter by absolute amount
          </p>
          <div className="flex items-center gap-2">
            <input
              type="number"
              inputMode="decimal"
              value={localMin}
              onChange={(e) => setLocalMin(e.target.value)}
              placeholder="Min"
              className={cn(inputSurfaceClass, "w-full px-2 py-1")}
            />
            <span className="text-xs text-muted-foreground">to</span>
            <input
              type="number"
              inputMode="decimal"
              value={localMax}
              onChange={(e) => setLocalMax(e.target.value)}
              placeholder="Max"
              className={cn(inputSurfaceClass, "w-full px-2 py-1")}
            />
          </div>
          <div className="mt-2 flex justify-end gap-2">
            <Button
              variant="secondary"
              size="sm"
              onClick={() => {
                onChange(null, null);
                close();
              }}
            >
              Clear
            </Button>
            <Button
              size="sm"
              onClick={() => {
                apply();
                close();
              }}
            >
              Apply
            </Button>
          </div>
        </div>
      )}
    </ResponsivePopover>
  );
}

const SCOPE_OPTIONS = Object.keys(SCOPE_LABELS) as TransactionScope[];

/** The toggles that need no popover: each shows how many rows it would keep. */
function quickFilters(filters: TransactionFilters) {
  return [
    {
      icon: StickyNote,
      label: "Notes",
      count: filters.notesCount,
      active: filters.hasNotes,
      set: filters.setHasNotes,
    },
    {
      icon: MessageCircleQuestion,
      label: "Discuss",
      count: filters.discussCount,
      active: filters.discuss,
      set: filters.setDiscuss,
    },
    {
      icon: HandCoins,
      label: "Settlement",
      count: filters.settlementCount,
      active: filters.settlement,
      set: filters.setSettlement,
    },
    {
      icon: Landmark,
      label: "Unassigned deposits",
      count: filters.unassignedCount,
      active: filters.unassigned,
      set: filters.setUnassigned,
    },
  ];
}

/** Search, scope, the filter popovers and toggles, then a removable chip per active filter. */
export function TransactionFilterBar({
  filters,
  lookups,
}: {
  filters: TransactionFilters;
  lookups: TransactionLookups;
}) {
  const quick = quickFilters(filters);
  return (
    <>
      <TransactionSearch
        value={filters.query}
        onChange={filters.setQuery}
        filteredCount={filters.filtered.length}
        totalCount={filters.totalCount}
      />
      <div className="flex flex-wrap items-center gap-2">
        <SegmentedControl
          options={SCOPE_OPTIONS.map((value) => ({
            value,
            label: `${SCOPE_LABELS[value]} · ${filters.scopeCounts[value]}`,
          }))}
          value={filters.scope}
          onChange={filters.setScope}
          shape="pill"
        />
        <PayerFilter
          persons={lookups.persons}
          activePayers={filters.payers}
          onChange={filters.setPayers}
        />
        <CategoryFilter
          groups={lookups.groups}
          activeCategories={filters.categories}
          onChange={filters.setCategories}
        />
        <TagFilter
          availableTags={filters.availableTags}
          activeTags={filters.tags}
          onChange={filters.setTags}
        />
        <AmountRangeFilter
          minAmount={filters.minAmount}
          maxAmount={filters.maxAmount}
          onChange={filters.setAmountRange}
        />
        {quick.map(({ icon: Icon, label, count, active, set }) => (
          <button
            key={label}
            type="button"
            aria-pressed={active}
            onClick={() => set(!active)}
            className={cn(
              "inline-flex items-center gap-1.5 rounded-lg border px-3 py-2.5 text-sm shadow-sm transition-colors sm:py-1.5",
              active
                ? "border-primary/30 bg-primary/10 text-primary"
                : "border-input bg-card text-secondary-foreground hover:bg-muted",
            )}
          >
            <Icon className="size-3.5" aria-hidden />
            {label}
            {count > 0 && (
              <span
                className={cn(
                  "inline-flex size-5 items-center justify-center rounded-full text-[11px] font-medium",
                  active
                    ? "bg-primary text-primary-foreground"
                    : "bg-muted text-muted-foreground",
                )}
              >
                {count}
              </span>
            )}
          </button>
        ))}
      </div>
      <ActiveFilterChips
        filters={filters}
        personNames={lookups.personNames}
        quick={quick}
      />
    </>
  );
}

function ActiveFilterChips({
  filters,
  personNames,
  quick,
}: {
  filters: TransactionFilters;
  personNames: Map<string, string>;
  quick: ReturnType<typeof quickFilters>;
}) {
  const without = (list: string[], item: string) =>
    list.filter((x) => x !== item);
  const { minAmount, maxAmount } = filters;
  const amount = [
    minAmount != null && `${formatCurrency(minAmount)}+`,
    maxAmount != null && `up to ${formatCurrency(maxAmount)}`,
  ].filter(Boolean);

  const chips: { key: string; label: string; onRemove: () => void }[] = [
    ...(filters.scope !== "all"
      ? [
          {
            key: "scope",
            label: SCOPE_LABELS[filters.scope],
            onRemove: () => filters.setScope("all"),
          },
        ]
      : []),
    ...(filters.query
      ? [
          {
            key: "query",
            label: `Search: "${filters.query}"`,
            onRemove: () => filters.setQuery(""),
          },
        ]
      : []),
    ...filters.payers.map((p) => ({
      key: `payer-${p}`,
      label: `Payer: ${payerFilterLabel(p, personNames)}`,
      onRemove: () => filters.setPayers(without(filters.payers, p)),
    })),
    ...filters.categories.map((c) => ({
      key: `cat-${c}`,
      label: c,
      onRemove: () => filters.setCategories(without(filters.categories, c)),
    })),
    ...filters.tags.map((t) => ({
      key: `tag-${t}`,
      label: `Tag: ${t}`,
      onRemove: () => filters.setTags(without(filters.tags, t)),
    })),
    ...(amount.length > 0
      ? [
          {
            key: "amount",
            label: `Amount: ${amount.join(", ")}`,
            onRemove: () => filters.setAmountRange(null, null),
          },
        ]
      : []),
    ...quick
      .filter((q) => q.active)
      .map((q) => ({
        key: q.label,
        label: q.label,
        onRemove: () => q.set(false),
      })),
  ];

  if (chips.length === 0) return null;

  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {chips.map(({ key, ...chip }) => (
        <RemovableChip key={key} {...chip} />
      ))}
      {chips.length > 1 && (
        <button
          type="button"
          onClick={filters.clearAll}
          className="rounded text-xs text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          Clear all
        </button>
      )}
    </div>
  );
}
