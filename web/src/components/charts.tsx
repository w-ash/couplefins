import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

/** The tick style and bare lines every chart axis uses. Spread it on XAxis or YAxis. */
export const AXIS_PROPS = {
  tick: { fontSize: 10, fill: "var(--color-muted-foreground)" },
  tickLine: false,
  axisLine: false,
} as const;

/** A Recharts tooltip `content` that renders the hovered row, or nothing. */
export function chartTooltip<T>(render: (row: T) => ReactNode) {
  return ({
    active,
    payload,
  }: {
    active?: boolean;
    payload?: ReadonlyArray<{ payload?: unknown }>;
  }) => {
    const row = payload?.[0]?.payload as T | undefined;
    return active && row ? render(row) : null;
  };
}

/** The popover shell every chart tooltip uses, with an optional title line. */
export function ChartTooltipShell({
  title,
  children,
}: {
  title?: string;
  children: ReactNode;
}) {
  return (
    <div className="rounded-lg border border-border bg-popover px-3 py-1.5 text-xs shadow-md">
      {title && <p className="mb-0.5 font-medium text-foreground">{title}</p>}
      {children}
    </div>
  );
}

export function ChartTooltipRow({
  label,
  value,
  swatch,
  muted,
}: {
  label: string;
  value: string;
  swatch?: string;
  muted?: boolean;
}) {
  return (
    <div className={cn("flex items-center gap-2", muted && "opacity-60")}>
      {swatch && (
        <span
          aria-hidden
          className="inline-block size-2 shrink-0 rounded-sm"
          style={{ background: swatch }}
        />
      )}
      <span className="text-muted-foreground">{label}</span>
      <span className="ml-auto font-medium tabular-nums text-foreground">
        {value}
      </span>
    </div>
  );
}

/** A short solid line in a series color, for a legend. */
export function LineSwatch({ color }: { color: string }) {
  return (
    <span
      className="h-0.5 w-3 rounded-full"
      style={{ backgroundColor: color }}
    />
  );
}

/** A chart's key: each entry a swatch, then its words. */
export function ChartLegend({
  items,
}: {
  items: { label: string; swatch: ReactNode }[];
}) {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
      {items.map((item) => (
        <li key={item.label} className="flex items-center gap-1.5">
          <span aria-hidden className="flex items-center">
            {item.swatch}
          </span>
          {item.label}
        </li>
      ))}
    </ul>
  );
}
