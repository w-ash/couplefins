import { ArrowLeft, Landmark } from "lucide-react";
import { Link } from "react-router";
import { useGetAreas } from "@/api/generated/work/work";
import { PageHeader } from "@/components/PageHeader";
import { PageError, PageLoading } from "@/components/PageStates";
import { AreaFigures } from "@/components/work/PlanFigures";
import { cn } from "@/lib/cn";
import { PAGE_PADDING } from "@/lib/layout";

/** Each area's plan figures beside its open work count. */
export function WorkAreasPage() {
  const { data, isLoading, error, refetch } = useGetAreas();
  const view = data?.status === 200 ? data.data : undefined;
  return (
    <div className={cn("mx-auto max-w-3xl", PAGE_PADDING)}>
      <Link
        to="/work"
        className="mb-3 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="size-4" />
        Work
      </Link>
      <PageHeader icon={<Landmark className="size-6" />} title="Areas" />
      {isLoading && <PageLoading label="Loading the areas..." />}
      {!isLoading && !view && (
        <PageError error={error} onRetry={() => refetch()} />
      )}
      {view && <AreaFigures view={view} />}
    </div>
  );
}
