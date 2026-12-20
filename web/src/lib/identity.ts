import { create } from "zustand";

import type { PersonResponse } from "@/api/generated/model";
import { keepTypedAddsOf } from "./typed-adds";

type Identity = Pick<PersonResponse, "id" | "name">;

interface IdentityState {
  currentPersonId: string | null;
  currentPersonName: string | null;
  setFromAuthResponse: (person: Identity) => void;
  clearIdentity: () => void;
}

export const useIdentityStore = create<IdentityState>()((set) => ({
  currentPersonId: null,
  currentPersonName: null,
  setFromAuthResponse: (person) => {
    keepTypedAddsOf(person.id);
    set({ currentPersonId: person.id, currentPersonName: person.name });
  },
  clearIdentity: () => set({ currentPersonId: null, currentPersonName: null }),
}));

/** Mutation options for a call that signs a person in: hold who they are, then run `onSuccess`. */
export function signedIn(onSuccess: () => void) {
  return {
    mutation: {
      onSuccess: (person: Identity) => {
        useIdentityStore.getState().setFromAuthResponse(person);
        onSuccess();
      },
    },
  };
}
