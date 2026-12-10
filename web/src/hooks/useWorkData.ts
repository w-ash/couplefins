import type { PersonResponse } from "@/api/generated/model";
import { useGetPersons } from "@/api/generated/persons/persons";
import { useGetTracker } from "@/api/generated/work/work";
import { useTrackerIndex } from "@/lib/work";

const NO_PERSONS: PersonResponse[] = [];

/** The whole tracker, the two people, and an index over both, for the Work pages. */
export function useWorkData() {
  const tracker = useGetTracker();
  const persons = useGetPersons();
  const data = tracker.data?.status === 200 ? tracker.data.data : undefined;
  const people = persons.data?.status === 200 ? persons.data.data : NO_PERSONS;
  const index = useTrackerIndex(data, people);
  return {
    tracker: data,
    persons: people,
    index,
    isLoading: tracker.isLoading,
    error: tracker.error,
    refetch: tracker.refetch,
  };
}
