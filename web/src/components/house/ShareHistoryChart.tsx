import { useMemo } from "react";
import {
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { ShareHistoryPointResponse } from "@/api/generated/model";
import {
  AXIS_PROPS,
  ChartLegend,
  ChartTooltipRow,
  ChartTooltipShell,
  chartTooltip,
  LineSwatch,
} from "@/components/charts";
import { formatCurrency, formatMonthYear, formatPercent } from "@/lib/format";
import { forOwner, type Owner } from "@/lib/house";
import { getPersonChartColor } from "@/lib/persons";

/** One served month: its label, the point itself, and each owner's percent by id. */
interface Row {
  label: string;
  point: ShareHistoryPointResponse;
  [ownerId: string]: string | number | ShareHistoryPointResponse;
}

/** Each owner's percentage of the house, one point per served month. */
export function ShareHistoryChart({
  history,
  owners,
  getPersonIndex,
  height = 160,
}: {
  history: ShareHistoryPointResponse[];
  owners: Owner[];
  getPersonIndex: (id: string) => number;
  height?: number;
}) {
  const rows = useMemo(
    () =>
      history.map(
        (point): Row => ({
          label: formatMonthYear(point.year, point.month),
          point,
          ...Object.fromEntries(
            owners.map((o) => [
              o.id,
              forOwner(point.owners, o.id)?.percent ?? 0,
            ]),
          ),
        }),
      ),
    [history, owners],
  );
  const color = (id: string) => getPersonChartColor(getPersonIndex(id));
  return (
    <div className="space-y-2">
      <div
        role="img"
        aria-label={`Share of the house over time for ${owners.map((o) => o.name).join(" and ")}`}
      >
        <ResponsiveContainer width="100%" height={height}>
          <LineChart
            data={rows}
            margin={{ top: 8, right: 8, bottom: 0, left: 8 }}
          >
            <XAxis dataKey="label" {...AXIS_PROPS} minTickGap={24} />
            <YAxis hide domain={[0, 100]} />
            <Tooltip
              content={chartTooltip<Row>((row) => (
                <ChartTooltipShell title={row.label}>
                  {owners.map((o) => {
                    const share = forOwner(row.point.owners, o.id);
                    return (
                      <ChartTooltipRow
                        key={o.id}
                        label={o.name}
                        value={
                          share
                            ? `${formatCurrency(share.capital)} · ${formatPercent(share.percent)}`
                            : "—"
                        }
                        swatch={color(o.id)}
                      />
                    );
                  })}
                </ChartTooltipShell>
              ))}
            />
            {owners.map((o) => (
              <Line
                key={o.id}
                dataKey={o.id}
                stroke={color(o.id)}
                strokeWidth={2}
                dot={history.length < 2}
                isAnimationActive={false}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
      <ChartLegend
        items={owners.map((o) => ({
          label: o.name,
          swatch: <LineSwatch color={color(o.id)} />,
        }))}
      />
    </div>
  );
}
