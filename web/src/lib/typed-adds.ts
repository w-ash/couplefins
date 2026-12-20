import { create } from "zustand";

/**
 * The names typed for new records and not added, by the place they are typed in and the
 * Add there. The first is in the field; the others are refused ones that wait for it to
 * empty. They stay while the field is out of sight.
 */
export const useTypedAdds = create<Record<string, string[]>>()(() => ({}));
