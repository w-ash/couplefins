import { CalendarRange } from "lucide-react";
import { useMemo } from "react";
import { Card } from "@/components/Card";
import { WorkTimeline } from "@/components/work/WorkTimeline";
import { WorkViewShell } from "@/components/work/WorkViewShell";
import { useWorkData } from "@/hooks/useWorkData";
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
    <WorkViewShell
      icon={<CalendarRange className="size-6" />}
      title="Timeline"
      isLoading={isLoading}
      ready={!!timeline}
      error={error}
      onRetry={() => refetch()}
    >
      {timeline && (
        <Card as="section" aria-label="Six weeks" className="p-4 sm:p-6">
          <WorkTimeline timeline={timeline} index={index} />
        </Card>
      )}
    </WorkViewShell>
  );
}
