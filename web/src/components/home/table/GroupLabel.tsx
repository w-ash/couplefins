import type { ReactNode } from "react";
import { cn } from "@/lib/cn";
import { W } from "@/lib/home-words";

/** A group's color, as the server names it. */
export type GroupColor =
  | `chart-${0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11}`
  | "primary"
  | "warning"
  | "destructive"
  | "neutral";

/** Each color's fill and border, written out in full so Tailwind finds every class. */
const COLORS: Record<GroupColor, { fill: string; border: string }> = {
  "chart-0": { fill: "bg-[var(--chart-0)]", border: "border-[var(--chart-0)]" },
  "chart-1": { fill: "bg-[var(--chart-1)]", border: "border-[var(--chart-1)]" },
  "chart-2": { fill: "bg-[var(--chart-2)]", border: "border-[var(--chart-2)]" },
  "chart-3": { fill: "bg-[var(--chart-3)]", border: "border-[var(--chart-3)]" },
  "chart-4": { fill: "bg-[var(--chart-4)]", border: "border-[var(--chart-4)]" },
  "chart-5": { fill: "bg-[var(--chart-5)]", border: "border-[var(--chart-5)]" },
  "chart-6": { fill: "bg-[var(--chart-6)]", border: "border-[var(--chart-6)]" },
  "chart-7": { fill: "bg-[var(--chart-7)]", border: "border-[var(--chart-7)]" },
  "chart-8": { fill: "bg-[var(--chart-8)]", border: "border-[var(--chart-8)]" },
  "chart-9": { fill: "bg-[var(--chart-9)]", border: "border-[var(--chart-9)]" },
  "chart-10": {
    fill: "bg-[var(--chart-10)]",
    border: "border-[var(--chart-10)]",
  },
  "chart-11": {
    fill: "bg-[var(--chart-11)]",
    border: "border-[var(--chart-11)]",
  },
  primary: { fill: "bg-primary", border: "border-primary" },
  warning: { fill: "bg-warning", border: "border-warning" },
  destructive: { fill: "bg-destructive", border: "border-destructive" },
  neutral: { fill: "bg-placeholder", border: "border-placeholder" },
};

/** The fill and border classes of a group color; an unknown name is neutral. */
export function groupColorClasses(color: string): {
  fill: string;
  border: string;
} {
  return COLORS[color as GroupColor] ?? COLORS.neutral;
}

/**
 * A group's name: a swatch in its color, its label, and its count, which is read with
 * the name and shown beside it; then "Now" for the current group. A cut label shows in
 * full in its title. `renderName` wraps
 * the swatch, label and read count, as in the fold button, and leaves the shown count
 * and "Now" outside it.
 */
export function GroupLabel({
  label,
  count,
  color,
  isNow = false,
  renderName = (name) => name,
}: {
  label: string;
  count: number;
  color: string;
  isNow?: boolean;
  renderName?: (name: ReactNode) => ReactNode;
}) {
  return (
    <span className="flex min-w-0 items-center gap-2.5">
      {renderName(
        <span className="flex min-w-0 items-center gap-2">
          <span
            aria-hidden
            className={cn(
              "size-2.5 shrink-0 rounded-sm",
              groupColorClasses(color).fill,
            )}
          />
          <span
            title={label}
            className="truncate text-base font-bold text-foreground"
          >
            <span aria-hidden>{label}</span>
            <span className="sr-only">
              {W["group.fold_name"](label, count)}
            </span>
          </span>
        </span>,
      )}
      <span
        aria-hidden
        className="shrink-0 text-sm font-medium tabular-nums text-muted-foreground"
      >
        {count}
      </span>
      {isNow && (
        <span className="shrink-0 rounded-full bg-primary px-2 py-px text-xs font-medium text-primary-foreground">
          {W["group.now"]}
        </span>
      )}
    </span>
  );
}
