import { Network } from "lucide-react";
import { useMemo } from "react";
import { useSearchParams } from "react-router";
import { useGetFirstView } from "@/api/generated/work/work";
import { Card } from "@/components/Card";
import { NamedOptions, Select } from "@/components/form";
import { bothQueries, Loaded, Page } from "@/components/Page";
import { SegmentedControl } from "@/components/SegmentedControl";
import { MapWords } from "@/components/work/MapWords";
import { WorkGraph } from "@/components/work/WorkGraph";
import { WorkViewsNav } from "@/components/work/WorkViewsNav";
import { useEnumParam } from "@/hooks/useEnumParam";
import { useIsMobile } from "@/hooks/useIsMobile";
import { useWorkData } from "@/hooks/useWorkData";
import { WORK_BACK } from "@/lib/work";
import { graphOf, linksInWords, mapItems } from "@/lib/work-visuals";

type Shown = "words" | "drawing";
const SHOWN = new Set<Shown>(["words", "drawing"]);
const SHOWN_OPTIONS: { value: Shown; label: string }[] = [
  { value: "words", label: "In words" },
  { value: "drawing", label: "Drawing" },
];
/** The "Show" choice for every open project at once. */
const ALL = "all";

/**
 * Open work and its links: what each item is after, and what waits on it. It opens on
 * the first project in the first view's order; a phone reads it in words, a wider
 * screen as a drawing, and either can switch.
 */
export function WorkMapPage() {
  const { tracker, index, isLoading, error, refetch } = useWorkData();
  const firstView = useGetFirstView();
  const [shown, setShown] = useEnumParam<Shown>(
    "as",
    SHOWN,
    useIsMobile() ? "words" : "drawing",
  );
  const [params, setParams] = useSearchParams();
  const projects = useMemo(
    () => firstView.data?.projects.flatMap((g) => g.projects) ?? [],
    [firstView.data],
  );
  const picked = params.get("project") ?? projects[0]?.id ?? ALL;
  const projectId = picked === ALL ? null : picked;
  const graph = useMemo(
    () => graphOf(mapItems(index, projectId), index),
    [index, projectId],
  );
  const rows = useMemo(
    () => linksInWords(graph, index, projectId),
    [graph, index, projectId],
  );
  const pick = (value: string) =>
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      next.set("project", value);
      return next;
    });
  return (
    <Page
      width="5xl"
      icon={<Network className="size-6" />}
      title="Map"
      back={WORK_BACK}
      nav={<WorkViewsNav />}
    >
      <Loaded
        query={bothQueries(
          { data: tracker, isLoading, error, refetch },
          firstView,
        )}
        label="Loading the work..."
      >
        {() => (
          <Card as="section" aria-label="Map" className="space-y-4 max-sm:p-4">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
              <div className="sm:w-80">
                <Select label="Show" value={picked} onChange={pick}>
                  <NamedOptions records={projects} />
                  <option value={ALL}>All open work</option>
                </Select>
              </div>
              <SegmentedControl
                options={SHOWN_OPTIONS}
                value={shown}
                onChange={setShown}
                size="sm"
              />
            </div>
            {rows.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                {projectId
                  ? "Nothing open in this project."
                  : "No open work to map. Add a project on the Work page."}
              </p>
            ) : shown === "words" ? (
              <MapWords rows={rows} index={index} projectId={projectId} />
            ) : (
              <WorkGraph
                graph={graph}
                index={index}
                label="Dependency map"
                listLinks={false}
              />
            )}
          </Card>
        )}
      </Loaded>
    </Page>
  );
}
