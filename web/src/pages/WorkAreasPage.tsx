import { ChartLine } from "lucide-react";
import { useGetAreas, useGetAreaTrends } from "@/api/generated/work/work";
import { Card } from "@/components/Card";
import { AreaTrendCard } from "@/components/work/AreaTrendCard";
import { AsOf } from "@/components/work/PlanFigures";
import { WorkViewShell } from "@/components/work/WorkViewShell";

/** Each area's plan figures now, beside its open work, and its trend over the snapshot dates. */
export function WorkAreasPage() {
  const areas = useGetAreas();
  const trendsQuery = useGetAreaTrends();
  const view = areas.data?.status === 200 ? areas.data.data : undefined;
  const trends =
    trendsQuery.data?.status === 200 ? trendsQuery.data.data : undefined;
  return (
    <WorkViewShell
      icon={<ChartLine className="size-6" />}
      title="Areas"
      isLoading={areas.isLoading || trendsQuery.isLoading}
      ready={!!view && !!trends}
      error={areas.error ?? trendsQuery.error}
      onRetry={() => {
        void areas.refetch();
        void trendsQuery.refetch();
      }}
    >
      {trends?.length === 0 || !view?.as_of ? (
        <Card>
          <p className="text-sm text-muted-foreground">
            No figures from the plan model yet. They show here after its first
            push.
          </p>
        </Card>
      ) : (
        <div className="space-y-4">
          <AsOf asOf={view.as_of} />
          <div className="grid gap-4 lg:grid-cols-2">
            {trends?.map((trend) => (
              <AreaTrendCard
                key={trend.area_key}
                trend={trend}
                area={view.areas.find((a) => a.area_key === trend.area_key)}
              />
            ))}
          </div>
        </div>
      )}
    </WorkViewShell>
  );
}
