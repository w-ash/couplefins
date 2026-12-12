import { useQueryClient } from "@tanstack/react-query";
import { useIdentityStore } from "@/lib/identity";

/** Forget who is logged in and every cached answer, after the server ends the session. */
export function useLoggedOut() {
  const queryClient = useQueryClient();
  return () => {
    useIdentityStore.getState().clearIdentity();
    queryClient.clear();
  };
}
