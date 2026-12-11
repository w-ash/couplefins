import { Network } from "lucide-react";
import { useMemo } from "react";
import { useSearchParams } from "react-router";
import { Card } from "@/components/Card";
import { NamedOptions, Select } from "@/components/form";
import { Loaded, Page } from "@/components/Page";
import { WorkGraph } from "@/components/work/WorkGraph";
import { WorkViewsNav } from "@/components/work/WorkViewsNav";
import { useWorkData } from "@/hooks/useWorkData";
import { WORK_BACK } from "@/lib/work";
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
    <Page
      width="5xl"
      icon={<Network className="size-6" />}
      title="Map"
      back={WORK_BACK}
      nav={<WorkViewsNav />}
    >
      <Loaded
        query={{ data: tracker, isLoading, error, refetch }}
        label="Loading the work..."
      >
        {() => (
          <Card as="section" aria-label="Map" className="space-y-4 max-sm:p-4">
            <div className="max-w-sm">
              <Select
                label="Show"
                value={projectId ?? ""}
                onChange={(v) => setParams(v ? { project: v } : {})}
              >
                <option value="">All open work</option>
                <NamedOptions records={index.projects} />
              </Select>
            </div>
            {graph.items.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                No open work to map. Add a project on the Work page.
              </p>
            ) : (
              <WorkGraph graph={graph} index={index} label="Dependency map" />
            )}
          </Card>
        )}
      </Loaded>
    </Page>
  );
}
