import { PersonBadge } from "@/components/PersonBadge";
import type { usePersonMaps } from "@/lib/persons";

/** The couple's names and colors, as Settle Up reads them. */
export type People = ReturnType<typeof usePersonMaps>;

/** A person's name on their color. */
export function Person({
  people,
  id,
  size = "xs",
}: {
  people: People;
  id: string;
  size?: "xs" | "lg";
}) {
  return (
    <PersonBadge
      name={people.getPersonName(id)}
      accentColor={people.getPersonColor(id)}
      size={size}
    />
  );
}
