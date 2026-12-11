import { MapPinned } from "lucide-react";
import { useMemo } from "react";
import { Link } from "react-router";
import { Card } from "@/components/Card";
import { Loaded, Page } from "@/components/Page";
import { PlacesGrid } from "@/components/work/PlacesGrid";
import { WorkViewsNav } from "@/components/work/WorkViewsNav";
import { useWorkData } from "@/hooks/useWorkData";
import { actionLinkClass } from "@/lib/input-styles";
import { WORK_BACK } from "@/lib/work";
import { placesOf } from "@/lib/work-visuals";

/** Every place with its open items by state. */
export function WorkPlacesPage() {
  const { tracker, index, isLoading, error, refetch } = useWorkData();
  const cards = useMemo(
    () => (tracker ? placesOf(tracker.places, tracker.items) : undefined),
    [tracker],
  );
  return (
    <Page
      width="5xl"
      icon={<MapPinned className="size-6" />}
      title="Places"
      back={WORK_BACK}
      nav={<WorkViewsNav />}
    >
      <Loaded
        query={{ data: cards, isLoading, error, refetch }}
        label="Loading the work..."
      >
        {(cards) =>
          cards.length === 0 ? (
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
            <div className="space-y-4">
              <PlacesGrid cards={cards} index={index} />
              <Link to="/work/records" className={actionLinkClass}>
                Add or change places
              </Link>
            </div>
          )
        }
      </Loaded>
    </Page>
  );
}
