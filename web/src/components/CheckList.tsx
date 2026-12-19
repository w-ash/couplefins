import { useRef, useState } from "react";
import { useRovingFocus } from "@/hooks/useRovingFocus";
import { cn } from "@/lib/cn";
import { W } from "@/lib/home-words";
import { inputSurfaceClass } from "@/lib/input-styles";

export interface CheckListOption {
  value: string;
  label: string;
  count?: number;
  /** Words after the label, as why a choice is fixed. */
  note?: string;
  disabled?: boolean;
}

/**
 * A list of checkboxes with one Tab stop: Up and Down move among them, Space toggles.
 * Past `searchFrom` options, a search box above narrows the list by label.
 */
export function CheckList({
  labelledBy,
  options,
  checked,
  onToggle,
  searchFrom = 8,
  empty,
}: {
  /** The id of the heading that names the list. */
  labelledBy: string;
  options: CheckListOption[];
  checked: readonly string[];
  onToggle: (value: string) => void;
  searchFrom?: number;
  /** The words shown when there is no option at all. */
  empty: string;
}) {
  const [query, setQuery] = useState("");
  const listRef = useRef<HTMLFieldSetElement>(null);
  const onKeyDown = useRovingFocus(listRef, "input[type=checkbox]", {
    wrap: false,
  });
  const words = query.trim().toLowerCase();
  const shown = words
    ? options.filter((o) => o.label.toLowerCase().includes(words))
    : options;

  return (
    <div>
      {options.length > searchFrom && (
        <input
          type="search"
          aria-label={W["search.placeholder"]}
          placeholder={W["search.placeholder"]}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          className={cn(inputSurfaceClass, "mb-1 h-8 w-full px-2")}
        />
      )}
      <fieldset
        ref={listRef}
        aria-labelledby={labelledBy}
        onKeyDown={onKeyDown}
        className="min-w-0"
      >
        {shown.length === 0 ? (
          <p className="px-2 py-1.5 text-sm text-muted-foreground">
            {options.length === 0 ? empty : W["edit.no_match"]}
          </p>
        ) : (
          shown.map((option) => (
            <label
              key={option.value}
              className={cn(
                "flex min-h-11 items-center gap-2 rounded-md px-2 text-sm md:h-8 md:min-h-0",
                option.disabled
                  ? "cursor-not-allowed text-muted-foreground"
                  : "cursor-pointer hover:bg-muted",
              )}
            >
              <input
                type="checkbox"
                checked={checked.includes(option.value)}
                disabled={option.disabled}
                onChange={() => onToggle(option.value)}
                className="size-4 shrink-0 accent-primary"
              />
              <span className="flex-1 truncate" title={option.label}>
                {option.label}
              </span>
              {option.note && (
                <span className="shrink-0 text-xs text-muted-foreground">
                  {option.note}
                </span>
              )}
              {option.count !== undefined && (
                <span className="shrink-0 text-xs tabular-nums text-muted-foreground">
                  {option.count}
                </span>
              )}
            </label>
          ))
        )}
      </fieldset>
    </div>
  );
}
