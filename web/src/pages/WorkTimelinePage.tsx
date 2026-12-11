import { CalendarRange } from "lucide-react";
import { useMemo } from "react";
import { Card } from "@/components/Card";
import { Loaded, Page } from "@/components/Page";
import { WorkTimeline } from "@/components/work/WorkTimeline";
import { WorkViewsNav } from "@/components/work/WorkViewsNav";
import { useWorkData } from "@/hooks/useWorkData";
import { WORK_BACK } from "@/lib/work";
import { dayOf, timelineOf } from "@/lib/work-visuals";

/** Six weeks of dated work and every milestone, each against its baseline. */
export function WorkTimelinePage() {
  const { tracker, index, isLoading, error, refetch } = useWorkData();
  const timeline = useMemo(
    () =>
      tracker ? timelineOf(tracker.items, dayOf(tracker.as_of)) : undefined,
    [tracker],
  );
  return (
    <Page
      width="5xl"
      icon={<CalendarRange className="size-6" />}
      title="Timeline"
      back={WORK_BACK}
      nav={<WorkViewsNav />}
    >
      <Loaded
        query={{ data: timeline, isLoading, error, refetch }}
        label="Loading the work..."
      >
        {(timeline) => (
          <Card as="section" aria-label="Six weeks" className="max-sm:p-4">
            <WorkTimeline timeline={timeline} index={index} />
          </Card>
        )}
      </Loaded>
    </Page>
  );
}
