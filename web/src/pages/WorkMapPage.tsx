import { Network } from "lucide-react";
import { useMemo } from "react";
import { useSearchParams } from "react-router";
import { Card } from "@/components/Card";
import { WorkGraph } from "@/components/work/WorkGraph";
import { WorkViewShell } from "@/components/work/WorkViewShell";
import { useWorkData } from "@/hooks/useWorkData";
import { cn } from "@/lib/cn";
import { selectInputClass } from "@/lib/input-styles";
import { graphOf, mapItems } from "@/lib/work-visuals";

/** Open work and its links: what each item is part of, and what it waits on. */
export function WorkMapPage() {
  const { tracker, index, isLoading, error, refetch } = useWorkData();
  const [params, setParams] = useSearchParams();
  const projectId = params.get("project");
  const graph = useMemo(
    () => graphOf(mapItems(index, projectId), index),
    [index, projectId],
  );
  return (
    <WorkViewShell
      icon={<Network className="size-6" />}
      title="Dependency map"
      isLoading={isLoading}
      ready={!!tracker}
      error={error}
      onRetry={() => refetch()}
    >
      <Card as="section" aria-label="Map" className="space-y-4 p-4 sm:p-6">
        <label className="block max-w-sm space-y-1 text-sm">
          <span className="text-muted-foreground">Show</span>
          <select
            className={cn("w-full", selectInputClass)}
            value={projectId ?? ""}
            onChange={(e) =>
              setParams(e.target.value ? { project: e.target.value } : {})
            }
          >
            <option value="">All open work</option>
            {index.projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.title}
              </option>
            ))}
          </select>
        </label>
        {graph.items.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            No open work to map. Add a project on the Work page.
          </p>
        ) : (
          <WorkGraph graph={graph} index={index} label="Dependency map" />
        )}
      </Card>
    </WorkViewShell>
  );
}
