import { useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useCallback, useEffect, useState } from "react";
import { errorMessage } from "@/api/client";
import type { PersonResponse } from "@/api/generated/model";
import {
  getGetPersonsQueryKey,
  useGetPersons,
  useUpdatePerson,
} from "@/api/generated/persons/persons";
import { Button } from "@/components/Button";
import { InlineError } from "@/components/InlineError";
import { InlineSuccess } from "@/components/InlineSuccess";
import { Loaded } from "@/components/Page";
import { useTemporary } from "@/hooks/useTemporary";
import { baseInputClass } from "@/lib/input-styles";

function PersonAccountRow({ person }: { person: PersonResponse }) {
  const [value, setValue] = useState(person.adjustment_account);
  const [saved, setSaved] = useTemporary(false);
  const queryClient = useQueryClient();

  useEffect(() => {
    setValue(person.adjustment_account);
  }, [person.adjustment_account]);

  const mutation = useUpdatePerson({
    mutation: {
      onSuccess: () => {
        queryClient.invalidateQueries({ queryKey: getGetPersonsQueryKey() });
        setSaved(true);
      },
    },
  });

  const handleSubmit = useCallback(
    (e: FormEvent) => {
      e.preventDefault();
      const trimmed = value.trim();
      if (!trimmed || trimmed === person.adjustment_account) return;
      mutation.mutate({
        personId: person.id,
        data: { adjustment_account: trimmed },
      });
    },
    [value, person.adjustment_account, person.id, mutation],
  );

  const isDirty =
    value.trim() !== "" && value.trim() !== person.adjustment_account;

  return (
    <form
      onSubmit={handleSubmit}
      className="flex flex-col gap-3 sm:flex-row sm:items-start"
    >
      <div className="min-w-0 flex-1">
        <label
          htmlFor={`adj-account-${person.id}`}
          className="mb-1 block text-sm font-medium text-foreground"
        >
          {person.name}
        </label>
        <input
          id={`adj-account-${person.id}`}
          type="text"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          placeholder="e.g. Shared Expense Adjustments"
          className={`w-full ${baseInputClass} placeholder:text-muted-foreground`}
        />
        {mutation.error && (
          <div className="mt-1">
            <InlineError>
              {errorMessage(mutation.error, "Failed to save")}
            </InlineError>
          </div>
        )}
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
