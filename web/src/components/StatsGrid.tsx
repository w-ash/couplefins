import { useId } from "react";
import { cn } from "@/lib/cn";

interface Stat {
  label: string;
  value: string;
  description?: string;
  valueClassName?: string;
}

/** Columns by tile count: one row from `sm` up, two or one columns on phones. */
const COLUMNS: Record<number, string> = {
  2: "grid-cols-2",
  3: "grid-cols-1 sm:grid-cols-3",
  4: "grid-cols-2 sm:grid-cols-4",
};

/** Figure tiles, each named by its label. */
export function StatsGrid({ stats }: { stats: Stat[] }) {
  const id = useId();
  return (
    <div className={cn("grid gap-3", COLUMNS[stats.length])}>
      {stats.map((stat, i) => (
        <figure
          key={stat.label}
          aria-labelledby={`${id}-${i}`}
          className="flex flex-col justify-between rounded-lg border border-border bg-card p-4 shadow-sm"
        >
          <figcaption
            id={`${id}-${i}`}
            className="text-xs font-medium text-muted-foreground"
          >
            {stat.label}
          </figcaption>
          <p
            className={cn(
              "mt-1 text-right text-lg font-semibold tabular-nums",
              stat.valueClassName ?? "text-foreground",
            )}
          >
            {stat.value}
          </p>
          {stat.description && (
            <p className="mt-1 text-[11px] leading-tight text-muted-foreground/70">
              {stat.description}
            </p>
          )}
        </figure>
      ))}
    </div>
  );
}
