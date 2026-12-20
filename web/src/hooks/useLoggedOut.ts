import { useQueryClient } from "@tanstack/react-query";
import { useIdentityStore } from "@/lib/identity";
import { useTypedAdds } from "@/lib/typed-adds";

/**
 * Forget who is logged in, every cached answer and what is half typed, after the server
 * ends the session.
 */
export function useLoggedOut() {
  const queryClient = useQueryClient();
  return () => {
    useIdentityStore.getState().clearIdentity();
    queryClient.clear();
    useTypedAdds.setState({}, true);
  };
}
