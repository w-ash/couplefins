import { CheckCircle2, MapPin } from "lucide-react";
import { Link } from "react-router";
import { Pill } from "@/components/Pill";
import { STATE_LABELS, type TrackerIndex } from "@/lib/work";
import { openPath, type PlaceCard } from "@/lib/work-visuals";
import { StatePill } from "./StatePill";

/** Each place with its open items grouped by state; a place with none says it is clear. */
export function PlacesGrid({
  cards,
  index,
}: {
  cards: PlaceCard[];
  index: TrackerIndex;
}) {
  return (
    <ul
      aria-label="Places"
      className="grid items-start gap-3 sm:grid-cols-2 lg:grid-cols-3"
    >
      {cards.map(({ place, partOf, groups }) => {
        const open = groups.reduce((n, g) => n + g.items.length, 0);
        const headingId = `place-${place.id}`;
        return (
          <li key={place.id}>
            <section
              aria-labelledby={headingId}
              className="rounded-xl border border-border bg-card p-4 shadow-sm"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <h2
                    id={headingId}
                    className="flex items-center gap-1.5 font-medium text-foreground"
                  >
                    <MapPin
                      className="size-4 shrink-0 text-icon-muted"
                      aria-hidden
                    />
                    {place.name}
                  </h2>
                  {partOf && (
                    <p className="text-xs text-muted-foreground">
                      Part of {partOf}
                    </p>
                  )}
                </div>
                {open === 0 ? (
                  <Pill className="inline-flex items-center gap-1 bg-primary-muted text-primary-muted-foreground">
                    <CheckCircle2 className="size-3" aria-hidden />
                    Clear
                  </Pill>
                ) : (
                  <Pill>{open} open</Pill>
                )}
              </div>
              {groups.length > 0 && (
                <ul className="mt-3 space-y-2">
                  {groups.map((group) => (
                    <li
                      key={group.state}
                      aria-label={`${STATE_LABELS[group.state] ?? group.state}: ${group.items.length}`}
                    >
                      <div className="flex items-center gap-2">
                        <StatePill state={group.state} />
                        <span className="text-xs tabular-nums text-muted-foreground">
                          {group.items.length}
                        </span>
                      </div>
                      <ul className="mt-1 space-y-0.5 pl-1">
                        {group.items.map((item) => {
                          const path = openPath(index, item);
                          return (
                            <li key={item.id} className="text-sm">
                              {path ? (
                                <Link
                                  to={path}
                                  className="text-foreground underline-offset-2 hover:underline"
                                >
                                  {item.title}
                                </Link>
                              ) : (
                                <span className="text-foreground">
                                  {item.title}
                                </span>
                              )}
                            </li>
                          );
                        })}
                      </ul>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </li>
        );
      })}
    </ul>
  );
}
