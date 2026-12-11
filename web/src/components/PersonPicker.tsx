import { type ReactNode, useEffect, useRef } from "react";
import type { AuthPersonResponse } from "@/api/generated/model";
import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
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

/**
 * The chosen person's form: their badge, then the fields, focused on the first input.
 * With `onBack`, a "Not X?" button goes back to the choice.
 */
export function PersonForm({
  name,
  index,
  onSubmit,
  onBack,
  children,
}: {
  name: string;
  index: number;
  onSubmit: () => void;
  onBack?: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLFormElement>(null);
  useEffect(() => {
    ref.current?.querySelector("input")?.focus();
  }, []);
  return (
    <form
      ref={ref}
      onSubmit={(e) => {
        e.preventDefault();
        onSubmit();
      }}
      className="step-enter space-y-5"
    >
      <Card padding="compact" className="flex items-center gap-4">
        <PersonAvatar name={name} index={index} size="md" />
        <span className="font-medium text-foreground">{name}</span>
      </Card>
      {children}
      {onBack && (
        <Button variant="quiet" onClick={onBack} fullWidth>
          Not {name}?
        </Button>
      )}
    </form>
  );
}
