import { create } from "zustand";

/**
 * The names typed for new records and not added, by the place they are typed in and the
 * Add there. The first is in the field; the others are refused ones that wait for it to
 * empty. They stay while the field is out of sight, for the person who typed them.
 */
export const useTypedAdds = create<Record<string, string[]>>()(() => ({}));

let typist: string | null = null;

/**
 * Keeps the typed names for one person, and forgets another's: `person` is who logs in,
 * or null at a log out. A session that only ends keeps them, for its person to come back.
 */
export function keepTypedAddsOf(person: string | null) {
  if (person === typist) return;
  typist = person;
  useTypedAdds.setState({}, true);
}
