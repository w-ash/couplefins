import { QueryClientProvider } from "@tanstack/react-query";
import { renderHook } from "@testing-library/react";
import { expect, it } from "vitest";
import { useIdentityStore } from "@/lib/identity";
import { useTypedAdds } from "@/lib/typed-adds";
import { ALICE } from "@/test/persons";
import { createTestQueryClient } from "@/test/test-utils";
import { useLoggedOut } from "./useLoggedOut";

it("forgets what was half typed", () => {
  useIdentityStore.getState().setFromAuthResponse(ALICE);
  useTypedAdds.setState({ "/home/tasks add": ["Order tiles"] });
  const client = createTestQueryClient();
  const { result } = renderHook(() => useLoggedOut(), {
    wrapper: ({ children }) => (
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    ),
  });
  result.current();
  expect(useTypedAdds.getState()).toEqual({});
});
