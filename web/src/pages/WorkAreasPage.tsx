import { ChartLine } from "lucide-react";
import { useGetAreas, useGetAreaTrends } from "@/api/generated/work/work";
import { Card } from "@/components/Card";
import { bothQueries, Loaded, Page } from "@/components/Page";
import { AreaTrendCard } from "@/components/work/AreaTrendCard";
import { AsOf } from "@/components/work/PlanFigures";
import { WorkViewsNav } from "@/components/work/WorkViewsNav";
import { WORK_BACK } from "@/lib/work";

/** Each area's plan figures now, beside its open work, and its trend over the snapshot dates. */
export function WorkAreasPage() {
  const query = bothQueries(useGetAreas(), useGetAreaTrends());
  return (
    <Page
      width="5xl"
      icon={<ChartLine className="size-6" />}
      title="Areas"
      back={WORK_BACK}
      nav={<WorkViewsNav />}
    >
      <Loaded query={query} label="Loading the work...">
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
    </Page>
  );
}
