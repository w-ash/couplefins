import { cn } from "@/lib/cn";

interface Stat {
  label: string;
  value: string;
  description?: string;
  valueClassName?: string;
}

export function StatsGrid({ stats }: { stats: Stat[] }) {
  return (
    <div
      className={cn(
        "grid gap-3",
        stats.length <= 3
          ? "grid-cols-1 sm:grid-cols-3"
          : "grid-cols-2 sm:grid-cols-4",
      )}
    >
      {stats.map((stat) => (
        <div
          key={stat.label}
          className="flex flex-col justify-between rounded-lg border border-border bg-card p-4 shadow-sm"
        >
          {/* HousePage.test reads the value as the label wrapper's next sibling. */}
          <div>
            <p className="text-xs font-medium text-muted-foreground">
              {stat.label}
            </p>
          </div>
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
        </div>
      ))}
    </div>
  );
}
