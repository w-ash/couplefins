import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  CircleHelp,
  type LucideIcon,
  OctagonAlert,
} from "lucide-react";
import { useMemo } from "react";
import {
  Area,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type {
  AreaLineResponse,
  AreaTrendResponse,
  Band,
} from "@/api/generated/model";
import { Card } from "@/components/Card";
import {
  ChartTooltipRow,
  ChartTooltipShell,
} from "@/components/insights/chart-tooltip";
import { SectionHeader } from "@/components/SectionHeader";
import { cn } from "@/lib/cn";
import {
  formatCurrency,
  formatDate,
  formatMoney,
  formatPercent,
  plural,
} from "@/lib/format";
import { amountCellClass, cellClass, tableHeaderRowClass } from "@/lib/layout";
import {
  BAND_LABELS,
  overPercent,
  type TrendRow,
  trendChart,
} from "@/lib/work-visuals";

const FORECAST = "var(--chart-0)";
const COMMITTED = "var(--chart-2)";

const BAND_STYLE: Record<Band, { icon: LucideIcon; className: string }> = {
  within: {
    icon: CheckCircle2,
    className: "bg-primary-muted text-primary-muted-foreground",
  },
  watch: {
    icon: AlertCircle,
    className: "bg-warning-muted text-warning-muted-foreground",
  },
  over: {
    icon: AlertTriangle,
    className: "bg-warning-muted text-warning-muted-foreground",
  },
  well_over: {
    icon: OctagonAlert,
    className: "bg-destructive-muted text-destructive-muted-foreground",
  },
  unknown: { icon: CircleHelp, className: "bg-muted text-muted-foreground" },
};

/** Where a forecast sits against its budget: an icon and words, never color alone. */
function BandBadge({ band }: { band: Band }) {
  const { icon: Icon, className } = BAND_STYLE[band];
  return (
    <span
      className={cn(
        "inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-px text-xs font-medium",
        className,
      )}
    >
      <Icon className="size-3.5" aria-hidden />
      {BAND_LABELS[band]}
    </span>
  );
}

const compact = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  notation: "compact",
  maximumFractionDigits: 1,
});

function money(value: number | null): string {
  return value === null ? "—" : formatCurrency(value);
}

function TrendTooltip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: Array<{ payload?: unknown }>;
}) {
  const row = payload?.[0]?.payload as TrendRow | undefined;
  if (!active || !row) return null;
  return (
    <ChartTooltipShell title={formatDate(row.asOf)}>
      <ChartTooltipRow
        label="Forecast"
        value={money(row.forecast)}
        swatch={FORECAST}
      />
      <ChartTooltipRow
        label="Committed"
        value={money(row.committed)}
        swatch={COMMITTED}
      />
      <ChartTooltipRow
        label="Budget"
        value={money(row.budget)}
        swatch="var(--color-muted-foreground)"
      />
    </ChartTooltipShell>
  );
}

function Legend() {
  const lines = [
    { label: "Forecast", style: { backgroundColor: FORECAST } },
    { label: "Committed", style: { backgroundColor: COMMITTED } },
  ];
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
      {lines.map((l) => (
        <li key={l.label} className="flex items-center gap-1.5">
          <span
            aria-hidden
            className="h-0.5 w-3 rounded-full"
            style={l.style}
          />
          {l.label}
        </li>
      ))}
      <li className="flex items-center gap-1.5">
        <span
          aria-hidden
          className="w-3 border-t-2 border-dashed border-muted-foreground"
        />
        Budget
      </li>
      <li className="flex items-center gap-1.5">
        <span aria-hidden className="size-2.5 rounded-sm bg-warning/20" />
        5–10% over
      </li>
      <li className="flex items-center gap-1.5">
        <span aria-hidden className="size-2.5 rounded-sm bg-destructive/35" />
        Over 10%
      </li>
    </ul>
  );
}

/**
 * One area's budget, committed, and forecast at each snapshot date, with bands at 5% and
 * 10% over budget, the newest figures, and a table of every point.
 */
export function AreaTrendCard({
  trend,
  area,
}: {
  trend: AreaTrendResponse;
  area?: AreaLineResponse;
}) {
  const chart = useMemo(() => trendChart(trend.points), [trend.points]);
  const newest = trend.points.at(-1);
  const over = newest ? overPercent(newest) : null;
  const headingId = `area-${trend.area_key}`;
  const figures: [string, string | null][] = newest
    ? [
        ["Budget", newest.budget],
        ["Committed", newest.committed],
        ["Forecast", newest.forecast],
      ]
    : [];
  if (area?.spent != null) figures.push(["Spent", area.spent]);
  return (
    <Card as="section" aria-labelledby={headingId} className="space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <SectionHeader id={headingId} title={trend.name} />
          {area && (
            <p className="text-xs text-muted-foreground">
              {plural("open item", area.open_items)}
            </p>
          )}
        </div>
        {newest && <BandBadge band={newest.band} />}
      </div>
      {newest && (
        <dl
          className={cn(
            "grid gap-2 text-sm",
            figures.length === 4 ? "grid-cols-2 sm:grid-cols-4" : "grid-cols-3",
          )}
        >
          {figures.map(([label, value]) => (
            <div key={label}>
              <dt className="text-xs text-muted-foreground">{label}</dt>
              <dd className="font-medium tabular-nums text-foreground">
                {formatMoney(value)}
              </dd>
            </div>
          ))}
        </dl>
      )}
      {over !== null && (
        <p className="text-sm text-muted-foreground">
          Forecast {formatPercent(Math.abs(over))} {over > 0 ? "over" : "under"}{" "}
          budget
        </p>
      )}
      <div
        role="img"
        aria-label={`${trend.name}: budget, committed, and forecast at ${trend.points.length} snapshot dates`}
      >
        <ResponsiveContainer width="100%" height={200}>
          <ComposedChart
            data={chart.rows}
            margin={{ top: 8, right: 8, bottom: 0, left: 0 }}
          >
            <XAxis
              dataKey="asOf"
              tickFormatter={formatDate}
              tick={{ fontSize: 10, fill: "var(--color-muted-foreground)" }}
              tickLine={false}
              axisLine={false}
              minTickGap={24}
            />
            <YAxis
              domain={chart.domain}
              ticks={chart.ticks}
              width={48}
              tickFormatter={(v: number) => compact.format(v)}
              tick={{ fontSize: 10, fill: "var(--color-muted-foreground)" }}
              tickLine={false}
              axisLine={false}
            />
            <Tooltip content={<TrendTooltip />} />
            <Area
              dataKey="over"
              stroke="none"
              fill="var(--color-warning)"
              fillOpacity={0.16}
              isAnimationActive={false}
              activeDot={false}
            />
            <Area
              dataKey="wellOver"
              stroke="none"
              fill="var(--color-destructive)"
              fillOpacity={0.34}
              isAnimationActive={false}
              activeDot={false}
            />
            <Line
              dataKey="budget"
              stroke="var(--color-muted-foreground)"
              strokeWidth={1.5}
              strokeDasharray="4 3"
              dot={false}
              activeDot={false}
              isAnimationActive={false}
            />
            <Line
              dataKey="committed"
              stroke={COMMITTED}
              strokeWidth={2}
              dot={chart.rows.length < 2}
              isAnimationActive={false}
            />
            <Line
              dataKey="forecast"
              stroke={FORECAST}
              strokeWidth={2}
              dot={chart.rows.length < 2}
              isAnimationActive={false}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <Legend />
      <details className="text-sm">
        <summary className="cursor-pointer text-muted-foreground">
          Figures by date
        </summary>
        <div className="mt-2 overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className={tableHeaderRowClass}>
                <th className={cellClass}>As of</th>
                <th className={amountCellClass}>Budget</th>
                <th className={amountCellClass}>Committed</th>
                <th className={amountCellClass}>Forecast</th>
                <th className={cellClass}>Band</th>
              </tr>
            </thead>
            <tbody>
              {trend.points.map((p) => (
                <tr key={p.as_of} className="border-b border-border-muted">
                  <td className={cn(cellClass, "whitespace-nowrap")}>
                    {formatDate(p.as_of)}
                  </td>
                  {[p.budget, p.committed, p.forecast].map((v, i) => (
                    <td
                      // biome-ignore lint/suspicious/noArrayIndexKey: three fixed columns
                      key={i}
                      className={amountCellClass}
                    >
                      {formatMoney(v)}
                    </td>
                  ))}
                  <td className={cellClass}>{BAND_LABELS[p.band]}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </Card>
  );
}
