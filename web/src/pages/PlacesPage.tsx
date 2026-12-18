import { MapPinned } from "lucide-react";
import { useMemo } from "react";
import { Link } from "react-router";
import { Card } from "@/components/Card";
import { PlacesGrid } from "@/components/home/PlacesGrid";
import { Loaded, Page } from "@/components/Page";
import { useHomeData } from "@/hooks/useHomeData";
import { HOME_BACK } from "@/lib/home";
import { placesOf } from "@/lib/home-visuals";
import { actionLinkClass } from "@/lib/input-styles";
import { HOME_ROOT } from "@/lib/navigation";

/** Every place with its open items by state. */
export function PlacesPage() {
  const { home, index, isLoading, error, refetch } = useHomeData();
  const cards = useMemo(
    () => (home ? placesOf(home.places, home.items) : undefined),
    [home],
  );
  return (
    <Page
      width="5xl"
      icon={<MapPinned className="size-6" />}
      title="Places"
      back={HOME_BACK}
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
                <Link
                  to={`${HOME_ROOT}/records`}
                  className="text-foreground underline"
                >
                  People and firms
                </Link>
                .
              </p>
            </Card>
          ) : (
            <div className="space-y-4">
              <PlacesGrid cards={cards} index={index} />
              <Link to={`${HOME_ROOT}/records`} className={actionLinkClass}>
                Add or change places
              </Link>
            </div>
          )
        }
      </Loaded>
    </Page>
  );
}
