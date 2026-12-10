import { MapPinned } from "lucide-react";
import { useMemo } from "react";
import { Link } from "react-router";
import { Card } from "@/components/Card";
import { PlacesGrid } from "@/components/work/PlacesGrid";
import { WorkViewShell } from "@/components/work/WorkViewShell";
import { useWorkData } from "@/hooks/useWorkData";
import { placesOf } from "@/lib/work-visuals";

/** Every place with its open items by state. */
export function WorkPlacesPage() {
  const { tracker, index, isLoading, error, refetch } = useWorkData();
  const cards = useMemo(
    () => (tracker ? placesOf(tracker.places, tracker.items) : []),
    [tracker],
  );
  return (
    <WorkViewShell
      icon={<MapPinned className="size-6" />}
      title="Places"
      isLoading={isLoading}
      ready={!!tracker}
      error={error}
      onRetry={() => refetch()}
    >
      {cards.length === 0 ? (
        <Card>
          <p className="text-sm text-muted-foreground">
            No places yet. Add one on{" "}
            <Link to="/work/records" className="text-foreground underline">
              Parties and places
            </Link>
            .
          </p>
        </Card>
      ) : (
        <PlacesGrid cards={cards} index={index} />
      )}
    </WorkViewShell>
  );
}
