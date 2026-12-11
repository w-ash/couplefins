import type { AuthPersonResponse } from "@/api/generated/model";
import { PersonAvatar } from "@/components/PersonAvatar";

export function PersonPicker({
  persons,
  onSelect,
}: {
  persons: AuthPersonResponse[];
  onSelect: (name: string) => void;
}) {
  return (
    <fieldset
      aria-label="Choose your profile"
      className="step-enter grid gap-4 border-none p-0"
    >
      {persons.map((person, index) => (
        <button
          key={person.name}
          type="button"
          onClick={() => onSelect(person.name)}
          className="group flex items-center gap-4 rounded-xl border border-border bg-card p-6 shadow-sm transition-all duration-150 hover:border-primary hover:shadow-md"
        >
          <PersonAvatar name={person.name} index={index} size="lg" />
          <span className="font-semibold text-lg text-foreground">
            {person.name}
          </span>
        </button>
      ))}
    </fieldset>
  );
}

export function SelectedPersonBadge({
  name,
  index,
}: {
  name: string;
  index: number;
}) {
  return (
    <div className="flex items-center gap-4 rounded-xl border border-border bg-card p-5 shadow-sm">
      <PersonAvatar name={name} index={index} size="md" />
      <span className="font-medium text-foreground">{name}</span>
    </div>
  );
}
