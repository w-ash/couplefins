import { useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import type { PersonResponse } from "@/api/generated/model";
import {
  getGetPersonsQueryKey,
  useGetPersons,
  useUpdatePerson,
} from "@/api/generated/persons/persons";
import { Button } from "@/components/Button";
import { FormError, TextField } from "@/components/form";
import { InlineSuccess } from "@/components/InlineSuccess";
import { Loaded } from "@/components/Page";
import { useTemporary } from "@/hooks/useTemporary";

function PersonAccountRow({ person }: { person: PersonResponse }) {
  // The typed name, or null to show the saved one.
  const [draft, setDraft] = useState<string | null>(null);
  const [saved, setSaved] = useTemporary(false);
  const queryClient = useQueryClient();

  const mutation = useUpdatePerson({
    mutation: {
      onSuccess: () => {
        queryClient.invalidateQueries({ queryKey: getGetPersonsQueryKey() });
        setDraft(null);
        setSaved(true);
      },
    },
  });

  const value = draft ?? person.adjustment_account;
  const trimmed = value.trim();
  const isDirty = trimmed !== "" && trimmed !== person.adjustment_account;

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!isDirty) return;
    mutation.mutate({
      personId: person.id,
      data: { adjustment_account: trimmed },
    });
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="flex flex-col gap-3 sm:flex-row sm:items-start"
    >
      <div className="min-w-0 flex-1 space-y-1">
        <TextField
          label={person.name}
          value={value}
          onChange={setDraft}
          placeholder="e.g. Shared Expense Adjustments"
        />
        <FormError error={mutation.error} fallback="Failed to save" />
      </div>
      <div className="sm:pt-6">
        {saved ? (
          <InlineSuccess>Saved</InlineSuccess>
        ) : (
          <Button
            type="submit"
            variant="secondary"
            size="sm"
            disabled={!isDirty}
            loading={mutation.isPending}
            loadingText="Saving"
          >
            Save Profile
          </Button>
        )}
      </div>
    </form>
  );
}

export function PersonAccountSettings({
  filterToPersonId,
}: {
  filterToPersonId?: string;
}) {
  const query = useGetPersons();
  const persons = (query.data ?? []).filter(
    (p) => !filterToPersonId || p.id === filterToPersonId,
  );

  return (
    <Loaded
      query={query}
      label="Loading profiles..."
      errorFallback="Failed to load profiles."
    >
      {() =>
        persons.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            No profiles set up yet. Complete setup first.
          </p>
        ) : (
          <div className="space-y-4">
            <p className="text-sm text-muted-foreground">
              Set the Monarch account name where each person imports adjustment
              transactions. Create this as a manual account in Monarch first.
            </p>
            {persons.map((person) => (
              <PersonAccountRow key={person.id} person={person} />
            ))}
          </div>
        )
      }
    </Loaded>
  );
}
