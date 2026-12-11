import { Bar, BarChart, ResponsiveContainer } from "recharts";
import type { SpendingTrendsResponse } from "@/api/generated/model";
import { Card } from "@/components/Card";
import { cn } from "@/lib/cn";
import { formatCurrency, getDeltaColorClass } from "@/lib/format";
import { buildHeadline } from "@/lib/insights-data";
import type { InsightsPeriod } from "@/lib/insights-filters";

/** The period's total, how it compares with the period before, and the year's months as small bars. */
export function InsightsHeadline({
  data,
  period,
  complete,
}: {
  data: SpendingTrendsResponse;
  period: InsightsPeriod;
  /** False while an upload is missing: the comparison waits. */
  complete: boolean;
}) {
  const { label, total, comparison } = buildHeadline(data, period);
  const months = [...data.monthly_totals].sort((a, b) => a.month - b.month);
  return (
    <Card className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <p className="text-sm font-medium text-muted-foreground">{label}</p>
        <p className="mt-1 text-3xl font-semibold tabular-nums text-foreground">
          {formatCurrency(total)}
        </p>
        <p className="mt-1 text-sm text-muted-foreground">
          {!complete ? (
            "Comparison waits for every upload"
          ) : comparison ? (
            <span
              className={cn(
                "font-medium",
                getDeltaColorClass(comparison.deltaPct),
              )}
            >
              {formatCurrency(Math.abs(comparison.deltaAmount))}{" "}
              {comparison.text}
            </span>
          ) : (
            "First period on record"
          )}
        </p>
      </div>
      {months.length > 0 && (
        <div className="w-full sm:w-64" data-testid="ytd-mini-chart">
          <ResponsiveContainer width="100%" height={44}>
            <BarChart
              data={months}
              margin={{ top: 0, right: 0, bottom: 0, left: 0 }}
            >
              <Bar
                dataKey="total_amount"
                fill="var(--color-primary)"
                fillOpacity={0.3}
                radius={[2, 2, 0, 0]}
                isAnimationActive={false}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </Card>
  );
}
