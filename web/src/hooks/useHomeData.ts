import { useGetAll } from "@/api/generated/home/home";
import type { PersonResponse } from "@/api/generated/model";
import { useGetPersons } from "@/api/generated/persons/persons";
import { useHomeIndex } from "@/lib/home";

const NO_PERSONS: PersonResponse[] = [];

/** All of Home, the two people, and an index over both, for the Home pages. */
export function useHomeData() {
  const home = useGetAll();
  const persons = useGetPersons();
  const people = persons.data ?? NO_PERSONS;
  const index = useHomeIndex(home.data, people);
  return {
    home: home.data,
    persons: people,
    index,
    isLoading: home.isLoading,
    error: home.error,
    refetch: home.refetch,
  };
}
