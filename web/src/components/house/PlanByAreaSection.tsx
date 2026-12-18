import {
  useGetAreas,
  useGetAreaTrends,
} from "@/api/generated/ownership/ownership";
import { Card } from "@/components/Card";
import { AreaTrendCard } from "@/components/home/AreaTrendCard";
import { AsOf } from "@/components/home/PlanFigures";
import { bothQueries, Loaded } from "@/components/Page";
import { SectionHeader } from "@/components/SectionHeader";

/** The two reads Plan by area draws: each area's figures now, and its trends. */
export function usePlanByArea() {
  return bothQueries(useGetAreas(), useGetAreaTrends());
}

/** Each area's plan figures now, beside its open items, and its trend over the snapshot dates. */
export function PlanByAreaSection({
  query,
}: {
  query: ReturnType<typeof usePlanByArea>;
}) {
  return (
    <section aria-labelledby="plan-by-area">
      <SectionHeader
        id="plan-by-area"
        title="Plan by area"
        description="Each area's budget, committed, and forecast from the plan model."
      />
      <Loaded query={query} label="Loading the plan figures..." inline>
        {([view, trends]) =>
          trends.length === 0 || !view.as_of ? (
            <Card>
              <p className="text-sm text-muted-foreground">
                No figures from the plan model yet. They show here after its
                first push.
              </p>
            </Card>
          ) : (
            <div className="space-y-4">
              <AsOf asOf={view.as_of} />
              <div className="grid gap-4 lg:grid-cols-2">
                {trends.map((trend) => (
                  <AreaTrendCard
                    key={trend.area_key}
                    trend={trend}
                    area={view.areas.find((a) => a.area_key === trend.area_key)}
                  />
                ))}
              </div>
            </div>
          )
        }
      </Loaded>
    </section>
  );
}
