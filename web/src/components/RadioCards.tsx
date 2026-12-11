import { type ReactNode, useId } from "react";
import { cn } from "@/lib/cn";

export interface RadioCardOption<T extends string> {
  value: T;
  label: ReactNode;
  /** A figure set at the right of the label, such as a date or an amount. */
  detail?: ReactNode;
  /** A line under the label. */
  description?: ReactNode;
}

/** A one-of-many choice shown as cards, each a label with optional detail. */
export function RadioCards<T extends string>({
  legend,
  hideLegend = false,
  options,
  value,
  onChange,
}: {
  legend: string;
  hideLegend?: boolean;
  options: RadioCardOption<T>[];
  value: T | null;
  onChange: (value: T) => void;
}) {
  const name = useId();
  return (
    <fieldset className="space-y-2">
      <legend
        className={cn(
          hideLegend ? "sr-only" : "mb-1.5 text-sm font-medium text-foreground",
        )}
      >
        {legend}
      </legend>
      {options.map((o) => (
        <label
          key={o.value}
          className={cn(
            "flex min-h-11 cursor-pointer items-start gap-3 rounded-lg border px-3 py-2.5 text-sm transition-colors duration-150 has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-ring",
            value === o.value
              ? "border-primary bg-primary-muted/40"
              : "border-border-muted hover:bg-muted/50",
          )}
        >
          <input
            type="radio"
            name={name}
            value={o.value}
            checked={value === o.value}
            onChange={() => onChange(o.value)}
            className="mt-0.5 accent-primary"
          />
          <span className="min-w-0 flex-1">
            <span className="flex flex-wrap items-baseline justify-between gap-x-2">
              <span className="font-medium text-foreground">{o.label}</span>
              {o.detail && (
                <span className="text-xs tabular-nums text-muted-foreground">
                  {o.detail}
                </span>
              )}
            </span>
            {o.description && (
              <span className="block text-xs text-muted-foreground">
                {o.description}
              </span>
            )}
          </span>
        </label>
      ))}
    </fieldset>
  );
}
