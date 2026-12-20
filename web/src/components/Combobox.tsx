import { Check, Plus, X } from "lucide-react";
import {
  useCallback,
  useEffect,
  useId,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { cn } from "@/lib/cn";
import { W } from "@/lib/home-words";
import { useClickOutside } from "@/lib/use-click-outside";

export interface ComboboxOption {
  value: string;
  label: string;
  /** Muted words after the label. */
  detail?: string;
  group?: string;
  icon?: React.ReactNode;
}

interface ComboboxProps {
  /** The input's id, so a label can name it. */
  id?: string;
  mode: "single" | "multi";
  options: ComboboxOption[];
  value: string | string[];
  onChange: (value: string | string[]) => void;
  placeholder?: string;
  disabled?: boolean;
  allowCreate?: boolean;
  /**
   * The list is part of the surface around it, and stays open. It shows every option
   * from the top, with the current one marked; typing narrows it and makes the first
   * match active. It keeps the height it has with every option.
   */
  inline?: boolean;
  className?: string;
}

/** Where the list, or the words in its place, shows: over the page, or inline. */
const FLOATING =
  "absolute left-0 top-full z-50 mt-1.5 max-h-60 w-full rounded-lg border border-border bg-popover shadow-lg";
const INLINE = "mt-1 max-h-60";

function optionClass(highlighted: boolean): string {
  return cn(
    "flex cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-sm max-md:min-h-11",
    highlighted ? "bg-muted text-foreground" : "text-popover-foreground",
  );
}

/** A chip with a button that removes it. */
export function RemovableChip({
  label,
  onRemove,
  focused,
  disabled,
}: {
  label: string;
  onRemove: () => void;
  /** Set only in a combobox, where the arrow keys move between chips: the button then leaves the tab order. */
  focused?: boolean;
  disabled?: boolean;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-0.5 rounded-full py-px pr-0.5 pl-2.5 text-xs font-medium text-primary",
        focused ? "bg-primary/20 ring-1 ring-primary" : "bg-primary/10",
      )}
    >
      {label}
      <button
        type="button"
        aria-label={`Remove ${label}`}
        tabIndex={focused === undefined ? undefined : -1}
        onClick={(e) => {
          e.stopPropagation();
          onRemove();
        }}
        disabled={disabled}
        className="rounded-full p-1 hover:bg-primary/20 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <X className="size-3" aria-hidden />
      </button>
    </span>
  );
}

export function Combobox({
  id,
  mode,
  options,
  value,
  onChange,
  placeholder,
  disabled = false,
  allowCreate = true,
  inline = false,
  className,
}: ComboboxProps) {
  const [opened, setOpen] = useState(false);
  const open = inline || opened;
  const [query, setQuery] = useState("");
  const [highlightedIndex, setHighlightedIndex] = useState(-1);
  const [focusedChipIndex, setFocusedChipIndex] = useState(-1);

  const containerRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const listboxRef = useRef<HTMLDivElement>(null);

  const listboxId = useId();
  const optionIdPrefix = useId();

  // In single mode, sync input text with current value
  const singleOption = useMemo(() => {
    if (mode !== "single" || typeof value !== "string" || !value) return null;
    return options.find((o) => o.value === value) ?? null;
  }, [mode, value, options]);

  // An inline list marks its current option, and its input only narrows the list.
  const singleLabel = inline
    ? ""
    : (singleOption?.label ?? (typeof value === "string" ? value : ""));

  // Initialize query for single mode
  useEffect(() => {
    if (mode === "single") setQuery(singleLabel);
  }, [mode, singleLabel]);

  const selectedSet = useMemo(
    () => new Set(mode === "multi" ? (value as string[]) : []),
    [mode, value],
  );

  // Filter options
  const filtered = useMemo(() => {
    const words = query.toLowerCase().split(/\s+/);
    return options.filter((o) => {
      if (mode === "multi" && selectedSet.has(o.value)) return false;
      const label = o.label.toLowerCase();
      return words.every((word) => label.includes(word));
    });
  }, [options, query, mode, selectedSet]);

  // Group filtered options for rendering
  const groups = useMemo(() => {
    const hasGroups = filtered.some((o) => o.group);
    if (!hasGroups) return [{ name: null, items: filtered }];

    const map = new Map<string, ComboboxOption[]>();
    for (const opt of filtered) {
      const g = opt.group ?? "Other";
      const arr = map.get(g);
      if (arr) arr.push(opt);
      else map.set(g, [opt]);
    }
    return [...map.entries()].map(([name, items]) => ({ name, items }));
  }, [filtered]);

  // Flat list of filtered options (for keyboard nav indexing)
  const flatFiltered = useMemo(() => groups.flatMap((g) => g.items), [groups]);

  // Should we show a "Create" option?
  const showCreate = useMemo(() => {
    if (!allowCreate || !query.trim()) return false;
    const q = query.trim().toLowerCase();
    return !options.some((o) => o.value.toLowerCase() === q);
  }, [allowCreate, query, options]);

  // Total navigable items (filtered + optional create)
  const totalItems = flatFiltered.length + (showCreate ? 1 : 0);

  const closeDropdown = useCallback(() => {
    setOpen(false);
    setHighlightedIndex(-1);
    if (mode === "single") setQuery(singleLabel);
  }, [mode, singleLabel]);

  useClickOutside(containerRef, open, closeDropdown);

  const selectOption = useCallback(
    (optValue: string) => {
      if (mode === "single") {
        onChange(optValue);
        closeDropdown();
      } else {
        const arr = value as string[];
        onChange([...arr, optValue]);
        setQuery("");
        setHighlightedIndex(-1);
        // Keep dropdown open in multi mode
      }
    },
    [mode, value, onChange, closeDropdown],
  );

  // Text typed since the last choice.
  const typed =
    query.trim() !== "" && query !== (mode === "single" ? singleLabel : "");

  /** Chooses the option the typed text names, else the text itself. */
  const selectTyped = useCallback(() => {
    const q = query.trim().toLowerCase();
    const next =
      options.find(
        (o) => o.value.toLowerCase() === q || o.label.toLowerCase() === q,
      )?.value ?? query.trim();
    if (selectedSet.has(next)) setQuery("");
    else selectOption(next);
  }, [query, options, selectedSet, selectOption]);

  const removeChip = useCallback(
    (chipValue: string) => {
      if (mode !== "multi") return;
      const arr = value as string[];
      onChange(arr.filter((v) => v !== chipValue));
      setFocusedChipIndex(-1);
      inputRef.current?.focus();
    },
    [mode, value, onChange],
  );

  // Once an inline list's options have loaded, it holds its height as they narrow.
  const [held, setHeld] = useState<number>();
  const loaded = inline && options.length > 0;
  useLayoutEffect(() => {
    if (loaded) setHeld(listboxRef.current?.offsetHeight || undefined);
  }, [loaded]);

  // Scroll highlighted option into view
  useEffect(() => {
    if (highlightedIndex < 0 || !listboxRef.current) return;
    const optionEl = listboxRef.current.querySelector(
      `[data-option-index="${highlightedIndex}"]`,
    );
    optionEl?.scrollIntoView({ block: "nearest" });
  }, [highlightedIndex]);

  const handleInputChange = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      if (e.nativeEvent instanceof InputEvent && e.nativeEvent.isComposing)
        return;
      setQuery(e.target.value);
      setHighlightedIndex(inline && e.target.value.trim() ? 0 : -1);
      setFocusedChipIndex(-1);
      if (!open) setOpen(true);
    },
    [open, inline],
  );

  const handleKeyDown = useCallback(
    (e: React.KeyboardEvent) => {
      // Chip navigation (multi mode, input empty, dropdown closed)
      if (mode === "multi" && !open && !query) {
        const chips = value as string[];
        if (chips.length === 0) return;

        if (e.key === "Backspace" && focusedChipIndex === -1) {
          // First backspace: focus last chip
          setFocusedChipIndex(chips.length - 1);
          e.preventDefault();
          return;
        }
        if (focusedChipIndex >= 0) {
          if (e.key === "Backspace" || e.key === "Delete") {
            removeChip(chips[focusedChipIndex]);
            e.preventDefault();
            return;
          }
          if (e.key === "ArrowLeft" && focusedChipIndex > 0) {
            setFocusedChipIndex(focusedChipIndex - 1);
            e.preventDefault();
            return;
          }
          if (e.key === "ArrowRight") {
            if (focusedChipIndex < chips.length - 1) {
              setFocusedChipIndex(focusedChipIndex + 1);
            } else {
              setFocusedChipIndex(-1);
            }
            e.preventDefault();
            return;
          }
        }
      }

      // Clear chip focus when typing
      if (focusedChipIndex >= 0 && e.key.length === 1) {
        setFocusedChipIndex(-1);
      }

      if (e.key === "ArrowDown") {
        e.preventDefault();
        if (!open) {
          setOpen(true);
          setHighlightedIndex(0);
        } else {
          setHighlightedIndex((prev) => (prev < totalItems - 1 ? prev + 1 : 0));
        }
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        if (!open) {
          setOpen(true);
          setHighlightedIndex(totalItems - 1);
        } else {
          setHighlightedIndex((prev) => (prev > 0 ? prev - 1 : totalItems - 1));
        }
      } else if (e.key === "Enter") {
        if (open && highlightedIndex >= 0) {
          e.preventDefault();
          e.stopPropagation();
          if (highlightedIndex < flatFiltered.length) {
            selectOption(flatFiltered[highlightedIndex].value);
          } else if (showCreate) {
            selectTyped();
          }
        } else if (allowCreate && typed) {
          e.preventDefault();
          e.stopPropagation();
          selectTyped();
        }
        // Otherwise let Enter propagate to the parent (form save)
      } else if (e.key === "Escape") {
        // An inline list closes with the surface around it.
        if (open && !inline) {
          e.preventDefault();
          e.stopPropagation();
          closeDropdown();
        }
        // If dropdown closed, let Escape propagate to parent (cancel edit)
      } else if (e.key === "Tab") {
        if (open) {
          closeDropdown();
        }
      } else if (e.key === "Home" && open) {
        e.preventDefault();
        setHighlightedIndex(0);
      } else if (e.key === "End" && open) {
        e.preventDefault();
        setHighlightedIndex(totalItems - 1);
      }
    },
    [
      mode,
      open,
      inline,
      query,
      value,
      focusedChipIndex,
      highlightedIndex,
      totalItems,
      flatFiltered,
      showCreate,
      allowCreate,
      typed,
      selectOption,
      selectTyped,
      removeChip,
      closeDropdown,
    ],
  );

  const handleFocus = useCallback(() => {
    if (!open && !disabled) {
      setOpen(true);
      if (mode === "single") {
        // Select all text on focus so user can immediately type to filter
        setTimeout(() => inputRef.current?.select(), 0);
      }
    }
  }, [open, disabled, mode]);

  const highlightedOptionId =
    highlightedIndex >= 0 && highlightedIndex < totalItems
      ? `${optionIdPrefix}-${highlightedIndex}`
      : undefined;

  // Precompute option-to-flat-index map for stable rendering
  const optionIndexMap = useMemo(() => {
    const map = new Map<string, number>();
    for (let i = 0; i < flatFiltered.length; i++) {
      map.set(flatFiltered[i].value, i);
    }
    return map;
  }, [flatFiltered]);

  return (
    <div ref={containerRef} className={cn("relative", className)}>
      <div
        className={cn(
          "flex flex-wrap items-center gap-1 rounded-lg border bg-card px-3 py-2 text-sm shadow-sm",
          disabled
            ? "border-input opacity-60"
            : open
              ? "border-ring ring-1 ring-ring"
              : "border-input",
        )}
      >
        {/* Multi-mode chips */}
        {mode === "multi" &&
          (value as string[]).map((v, i) => (
            <RemovableChip
              key={v}
              label={v}
              onRemove={() => removeChip(v)}
              focused={focusedChipIndex === i}
              disabled={disabled}
            />
          ))}

        {mode === "single" && singleOption?.icon && !open && (
          <span className="shrink-0 text-muted-foreground">
            {singleOption.icon}
          </span>
        )}

        <input
          ref={inputRef}
          id={id}
          type="text"
          role="combobox"
          aria-expanded={open}
          aria-autocomplete="list"
          aria-controls={listboxId}
          aria-activedescendant={highlightedOptionId}
          value={query}
          onChange={handleInputChange}
          onKeyDown={handleKeyDown}
          onFocus={handleFocus}
          onCompositionEnd={() => {
            // After IME composition ends, open if we have query text
            if (query && !open) setOpen(true);
          }}
          placeholder={
            mode === "multi" && (value as string[]).length > 0
              ? undefined
              : placeholder
          }
          disabled={disabled}
          className={cn(
            "min-w-16 flex-1 bg-transparent text-foreground outline-none placeholder:text-placeholder",
            inline && "max-md:text-base",
          )}
        />
      </div>

      {/* Dropdown listbox */}
      {open && totalItems > 0 && (
        <div
          ref={listboxRef}
          id={listboxId}
          role="listbox"
          className={cn(
            inline ? INLINE : cn(FLOATING, "p-1"),
            "overflow-y-auto",
          )}
          style={inline ? { height: held } : undefined}
        >
          {groups.map((group) => {
            const header = group.name ? (
              <div
                key={`group-${group.name}`}
                role="presentation"
                className="px-2 pt-2 pb-1 text-xs font-medium uppercase tracking-wider text-muted-foreground"
              >
                {group.name}
              </div>
            ) : null;

            const items = group.items.map((opt) => {
              const idx = optionIndexMap.get(opt.value) ?? -1;
              const isHighlighted = idx === highlightedIndex;
              const isSelected = mode === "single" && value === opt.value;
              return (
                <div
                  key={opt.value}
                  id={`${optionIdPrefix}-${idx}`}
                  role="option"
                  tabIndex={-1}
                  aria-selected={isSelected}
                  data-option-index={idx}
                  className={optionClass(isHighlighted)}
                  onMouseEnter={() => setHighlightedIndex(idx)}
                  onMouseDown={(e) => {
                    e.preventDefault();
                    selectOption(opt.value);
                  }}
                >
                  {opt.icon && (
                    <span className="shrink-0 text-muted-foreground">
                      {opt.icon}
                    </span>
                  )}
                  <span className="min-w-0 flex-1">
                    {opt.label}
                    {opt.detail && (
                      <span className="text-muted-foreground">
                        {" · "}
                        {opt.detail}
                      </span>
                    )}
                  </span>
                  {inline && isSelected && (
                    <Check aria-hidden className="size-4 shrink-0" />
                  )}
                </div>
              );
            });

            return [header, ...items];
          })}

          {showCreate && (
            <div
              id={`${optionIdPrefix}-${flatFiltered.length}`}
              role="option"
              tabIndex={-1}
              aria-selected={false}
              data-option-index={flatFiltered.length}
              className={optionClass(highlightedIndex === flatFiltered.length)}
              onMouseEnter={() => setHighlightedIndex(flatFiltered.length)}
              onMouseDown={(e) => {
                e.preventDefault();
                selectTyped();
              }}
            >
              <Plus className="size-3.5" />
              Create &ldquo;{query.trim()}&rdquo;
            </div>
          )}
        </div>
      )}

      {/* Here before its words, so they are said. */}
      <div aria-live="polite">
        {open && totalItems === 0 && (query || inline) && (
          <div
            className={cn(
              inline ? INLINE : FLOATING,
              "px-3 py-2 text-sm text-muted-foreground",
            )}
            style={inline ? { height: held } : undefined}
          >
            {/* An inline list's place waits, with no words, for its first options. */}
            {(!inline || options.length > 0) && W["edit.no_match"]}
          </div>
        )}
      </div>
    </div>
  );
}
