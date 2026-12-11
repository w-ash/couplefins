import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  CircleHelp,
  type LucideIcon,
  OctagonAlert,
} from "lucide-react";
import { useMemo, useState } from "react";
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
import {
  AXIS_PROPS,
  ChartLegend,
  ChartTooltipRow,
  ChartTooltipShell,
  chartTooltip,
  LineSwatch,
} from "@/components/charts";
import { DisclosureButton } from "@/components/ExpandChevron";
import { Section } from "@/components/Section";
import { ToneBadge } from "@/components/ToneBadge";
import { cn } from "@/lib/cn";
import {
  formatCompactCurrency,
  formatDate,
  formatMoney,
  formatPercent,
  plural,
} from "@/lib/format";
import { amountCellClass, cellClass, tableHeaderRowClass } from "@/lib/layout";
import type { Tone } from "@/lib/tone";
import { overPercent, type TrendRow, trendChart } from "@/lib/work-visuals";

const FORECAST = "var(--chart-0)";
const COMMITTED = "var(--chart-2)";

const BAND_STYLE: Record<
  Band,
  { icon: LucideIcon; tone: Tone; label: string }
> = {
  within: { icon: CheckCircle2, tone: "primary", label: "Within budget" },
  watch: { icon: AlertCircle, tone: "warning", label: "Up to 5% over" },
  over: { icon: AlertTriangle, tone: "warning", label: "5–10% over" },
  well_over: {
    icon: OctagonAlert,
    tone: "destructive",
    label: "More than 10% over",
  },
  unknown: { icon: CircleHelp, tone: "muted", label: "No budget to compare" },
};

/** Where a forecast sits against its budget: an icon and words, never color alone. */
function BandBadge({ band }: { band: Band }) {
  const { icon, tone, label } = BAND_STYLE[band];
  return (
    <ToneBadge tone={tone} icon={icon}>
      {label}
    </ToneBadge>
  );
}

const LEGEND = [
  { label: "Forecast", swatch: <LineSwatch color={FORECAST} /> },
  { label: "Committed", swatch: <LineSwatch color={COMMITTED} /> },
  {
    label: "Budget",
    swatch: (
      <span className="w-3 border-t-2 border-dashed border-muted-foreground" />
    ),
  },
  {
    label: "5–10% over",
    swatch: <span className="size-2.5 rounded-sm bg-warning/20" />,
  },
  {
    label: "Over 10%",
    swatch: <span className="size-2.5 rounded-sm bg-destructive/35" />,
  },
];

const trendTooltip = chartTooltip<TrendRow>((row) => (
  <ChartTooltipShell title={formatDate(row.asOf)}>
    <ChartTooltipRow
      label="Forecast"
      value={formatMoney(row.forecast)}
      swatch={FORECAST}
    />
    <ChartTooltipRow
      label="Committed"
      value={formatMoney(row.committed)}
      swatch={COMMITTED}
    />
    <ChartTooltipRow
      label="Budget"
      value={formatMoney(row.budget)}
      swatch="var(--color-muted-foreground)"
    />
  </ChartTooltipShell>
));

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
  const [figuresOpen, setFiguresOpen] = useState(false);
  const chart = useMemo(() => trendChart(trend.points), [trend.points]);
  const newest = trend.points.at(-1);
  const over = newest ? overPercent(newest) : null;
  const figures: [string, string | null][] = newest
    ? [
        ["Budget", newest.budget],
        ["Committed", newest.committed],
        ["Forecast", newest.forecast],
      ]
    : [];
  if (area?.spent != null) figures.push(["Spent", area.spent]);
  return (
    <Section
      id={`area-${trend.area_key}`}
      title={trend.name}
      meta={area && plural("open item", area.open_items)}
      action={newest && <BandBadge band={newest.band} />}
      className="space-y-3"
    >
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
              {...AXIS_PROPS}
              minTickGap={24}
            />
            <YAxis
              domain={chart.domain}
              ticks={chart.ticks}
              width={48}
              tickFormatter={formatCompactCurrency}
              {...AXIS_PROPS}
            />
            <Tooltip content={trendTooltip} />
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
      <ChartLegend items={LEGEND} />
      <div>
        <DisclosureButton
          expanded={figuresOpen}
          onToggle={() => setFiguresOpen(!figuresOpen)}
        >
          Figures by date
        </DisclosureButton>
        {figuresOpen && (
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
                    <td className={cellClass}>{BAND_STYLE[p.band].label}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </Section>
  );
}
