import { create } from "zustand";

interface Identity {
  id: string;
  name: string;
}

interface IdentityState {
  currentPersonId: string | null;
  currentPersonName: string | null;
  setFromAuthResponse: (person: Identity) => void;
  clearIdentity: () => void;
}

export const useIdentityStore = create<IdentityState>()((set) => ({
  currentPersonId: null,
  currentPersonName: null,
  setFromAuthResponse: (person) =>
    set({ currentPersonId: person.id, currentPersonName: person.name }),
  clearIdentity: () => set({ currentPersonId: null, currentPersonName: null }),
}));

/** Mutation options for a call that signs a person in: hold who they are, then run `onSuccess`. */
export function signedIn(onSuccess: () => void) {
  return {
    mutation: {
      // The generated response type is `unknown`; the server sends the person.
      onSuccess: (person: unknown) => {
        useIdentityStore.getState().setFromAuthResponse(person as Identity);
        onSuccess();
      },
    },
  };
}
