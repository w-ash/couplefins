import { ChevronRight } from "lucide-react";
import { useMemo, useState } from "react";
import type { SpendingFlowItem } from "@/api/generated/model";
import { Card } from "@/components/Card";
import { SpendingBars } from "@/components/insights/SpendingBars";
import { SpendingDonut } from "@/components/insights/SpendingDonut";
import { SpendingFlowChart } from "@/components/insights/SpendingFlowChart";
import { SpendingLegendTable } from "@/components/insights/SpendingLegendTable";
import { SectionHeader } from "@/components/SectionHeader";
import { SegmentedControl } from "@/components/SegmentedControl";
import { textLinkClass } from "@/lib/input-styles";
import {
  INSIGHTS_CHART_OPTIONS,
  INSIGHTS_GROUP_BY_OPTIONS,
  type InsightsChart,
  type InsightsGroupBy,
  useInsightsFilters,
} from "@/lib/insights-filters";
import {
  buildCategorySlices,
  buildGroupSlices,
  buildMerchantSlices,
  buildSankeyData,
  type DrillTo,
  type FlowContext,
  foldSlices,
  type SliceDatum,
} from "@/lib/spending-flow";

/** The way back from one group's categories to every group. */
function DrillBreadcrumb({
  group,
  onBack,
}: {
  group: string;
  onBack: () => void;
}) {
  return (
    <nav
      aria-label="Breakdown level"
      className="mb-3 flex items-center gap-1 text-xs"
    >
      <button type="button" onClick={onBack} className={textLinkClass}>
        All groups
      </button>
      <ChevronRight className="size-3 text-muted-foreground" aria-hidden />
      <span className="font-medium text-foreground">{group}</span>
    </nav>
  );
}

/**
 * The period's spending as a flow, a donut or bars, by group, category or
 * merchant. A group slice drills into its categories.
 */
export function WhereTheMoneyWent({
  flow,
  ctx,
  periodLabel,
}: {
  flow: SpendingFlowItem;
  ctx: FlowContext;
  periodLabel: string;
}) {
  const { chart, setChart, groupBy, setGroupBy } = useInsightsFilters();
  const [drilled, setDrilled] = useState<{ key: string; name: string } | null>(
    null,
  );

  const slices = useMemo<SliceDatum[]>(() => {
    if (groupBy === "merchant")
      return buildMerchantSlices(flow.top_merchants, ctx);
    if (groupBy === "category")
      return foldSlices(buildCategorySlices(flow.cells, ctx), ctx);
    if (drilled)
      return foldSlices(buildCategorySlices(flow.cells, ctx, drilled.key), ctx);
    return buildGroupSlices(flow.cells, ctx);
  }, [flow, ctx, groupBy, drilled]);
  const sankey = useMemo(
    () => (chart === "flow" ? buildSankeyData(flow.cells, ctx) : null),
    [chart, flow, ctx],
  );

  const drill: DrillTo = (slice) =>
    groupBy === "group" && !drilled && slice.groupKey !== null && !slice.members
      ? () => setDrilled({ key: slice.groupKey ?? "", name: slice.name })
      : null;
  const breadcrumb = drilled && (
    <DrillBreadcrumb group={drilled.name} onBack={() => setDrilled(null)} />
  );

  return (
    <section aria-labelledby="where-heading">
      {/* The chart selector stays put on the right; the group-by control
          appears to its left only when the chart uses it. */}
      <SectionHeader
        id="where-heading"
        title="Where the money went"
        description="Click any part of the chart or the legend to see its transactions"
        action={
          <div className="flex flex-wrap justify-end gap-2">
            {chart !== "flow" && (
              <SegmentedControl<InsightsGroupBy>
                options={INSIGHTS_GROUP_BY_OPTIONS}
                value={groupBy}
                onChange={setGroupBy}
                size="sm"
              />
            )}
            <SegmentedControl<InsightsChart>
              options={INSIGHTS_CHART_OPTIONS}
              value={chart}
              onChange={setChart}
              size="sm"
            />
          </div>
        }
      />
      <Card>
        {flow.cells.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            No spending in {periodLabel}. Pick another month or switch to year
            to date.
          </p>
        ) : sankey ? (
          <>
            <p className="mb-2 text-xs text-muted-foreground sm:hidden">
              Swipe sideways to see the whole flow, or switch to Bars.
            </p>
            <SpendingFlowChart dataset={sankey} />
            {sankey.droppedRefundOnly > 0 && (
              <p className="mt-2 text-xs text-muted-foreground">
                {sankey.droppedRefundOnly === 1
                  ? "1 refund-heavy line is left out of the flow; the table below still counts it."
                  : `${sankey.droppedRefundOnly} refund-heavy lines are left out of the flow; the table below still counts them.`}
              </p>
            )}
          </>
        ) : chart === "donut" ? (
          <>
            {breadcrumb}
            <div className="grid gap-4 lg:grid-cols-[280px_1fr] lg:items-start">
              <SpendingDonut
                slices={slices}
                centerLabel={drilled ? drilled.name : periodLabel}
                total={slices.reduce((s, x) => s + x.amount, 0)}
                drill={drill}
              />
              <SpendingLegendTable slices={slices} drill={drill} />
            </div>
          </>
        ) : (
          <>
            {breadcrumb}
            <SpendingBars slices={slices} drill={drill} />
          </>
        )}
      </Card>
    </section>
  );
}
