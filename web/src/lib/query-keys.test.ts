import {
  QueryClient,
  QueryClientProvider,
  QueryObserver,
} from "@tanstack/react-query";
import { renderHook } from "@testing-library/react";
import { createElement, type ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { invalidateEntity, useSaved } from "./query-keys";

/** Starts a client whose one active home read lands only when `land` runs. */
async function heldRead() {
  const client = new QueryClient();
  let reads = 0;
  let land: () => void = () => {};
  const observer = new QueryObserver(client, {
    queryKey: ["/api/v1/home/tasks"],
    queryFn: () => {
      reads += 1;
      if (reads === 1) return "first";
      return new Promise<string>((done) => (land = () => done("second")));
    },
  });
  const stop = observer.subscribe(() => {});
  await client.refetchQueries();
  return { client, reads: () => reads, land: () => land(), stop };
}

describe("invalidateEntity", () => {
  it("resolves once the active home reads have refetched", async () => {
    const { client, reads, land, stop } = await heldRead();

    let resolved = false;
    const refetch = invalidateEntity(client, "home").then(() => {
      resolved = true;
    });
    await Promise.resolve();
    expect(reads()).toBe(2);
    expect(resolved).toBe(false);
    land();
    await refetch;
    expect(client.getQueryData(["/api/v1/home/tasks"])).toBe("second");
    stop();
  });
});

describe("useSaved", () => {
  it("calls onDone only once the refetch has landed", async () => {
    const { client, land, stop } = await heldRead();
    const onDone = vi.fn(() => client.getQueryData(["/api/v1/home/tasks"]));
    const wrapper = ({ children }: { children: ReactNode }) =>
      createElement(QueryClientProvider, { client }, children);
    const { result } = renderHook(() => useSaved("home", onDone), { wrapper });

    const saved = result.current.mutation.onSuccess();
    await Promise.resolve();
    expect(onDone).not.toHaveBeenCalled();
    land();
    await saved;
    expect(onDone).toHaveReturnedWith("second");
    stop();
  });
});
