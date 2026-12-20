import { QueryClientProvider } from "@tanstack/react-query";
import { renderHook } from "@testing-library/react";
import { expect, it } from "vitest";
import { useTypedAdds } from "@/lib/typed-adds";
import { createTestQueryClient } from "@/test/test-utils";
import { useLoggedOut } from "./useLoggedOut";

it("forgets what was half typed, so the next person does not see it", () => {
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
