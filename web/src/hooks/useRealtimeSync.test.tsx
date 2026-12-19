import {
  QueryClient,
  QueryClientProvider,
  QueryObserver,
} from "@tanstack/react-query";
import { renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  HOME_WINDOW_MS,
  parseTouched,
  useRealtimeSync,
} from "./useRealtimeSync";

const handlers: ((data: Record<string, unknown>) => void)[] = [];
vi.mock("@/lib/event-source", () => ({
  subscribe: (handler: (data: Record<string, unknown>) => void) => {
    handlers.push(handler);
    return () => {
      handlers.splice(handlers.indexOf(handler), 1);
    };
  },
}));

beforeEach(() => {
  handlers.length = 0;
  vi.useFakeTimers();
});
afterEach(() => {
  vi.useRealTimers();
});

describe("useRealtimeSync", () => {
  it("refetches every Home query, each record's history and the plan figures too, on a home event", () => {
    const client = new QueryClient();
    const keys = [
      ["/api/v1/home/needs-you"],
      ["/api/v1/home/tasks"],
      ["/api/v1/home/records/abc/history"],
      ["/api/v1/ownership/areas"],
      ["/api/v1/ownership/items/abc/cost-lines"],
      ["/api/v1/house"],
    ];
    for (const key of keys) client.setQueryData(key, { ok: true });
    const wrapper = ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    );
    renderHook(() => useRealtimeSync(), { wrapper });

    for (const handler of handlers) handler({ entity: "home" });
    vi.advanceTimersByTime(HOME_WINDOW_MS);

    const stale = keys.map((key) => client.getQueryState(key)?.isInvalidated);
    expect(stale).toEqual([true, true, true, true, true, false]);
  });
});

describe("useRealtimeSync entity sets", () => {
  it("refetches a category edit's list and derived pages, and ignores an unknown event", () => {
    const client = new QueryClient();
    const keys = [
      ["/api/v1/category-groups"],
      ["/api/v1/dashboard"],
      ["/api/v1/home/tasks"],
    ];
    for (const key of keys) client.setQueryData(key, { ok: true });
    const wrapper = ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    );
    renderHook(() => useRealtimeSync(), { wrapper });

    for (const handler of handlers) handler({ entity: "nonsense" });
    expect(keys.some((key) => client.getQueryState(key)?.isInvalidated)).toBe(
      false,
    );

    for (const handler of handlers) handler({ entity: "category_groups" });
    const stale = keys.map((key) => client.getQueryState(key)?.isInvalidated);
    expect(stale).toEqual([true, true, false]);
  });
});

describe("useRealtimeSync home events that name what they touched", () => {
  it("refetches every home and ownership read, whatever the event names", () => {
    const client = new QueryClient();
    const keys = [
      ["/api/v1/home/tasks"],
      ["/api/v1/home/review"],
      ["/api/v1/home/records/other/history"],
      ["/api/v1/ownership/areas"],
      ["/api/v1/house"],
    ];
    for (const key of keys) client.setQueryData(key, { ok: true });
    const wrapper = ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    );
    renderHook(() => useRealtimeSync(), { wrapper });

    handlers.at(-1)?.({ entity: "home", kinds: ["party"], ids: ["p1"] });
    vi.advanceTimersByTime(HOME_WINDOW_MS);

    const stale = keys.map((key) => client.getQueryState(key)?.isInvalidated);
    expect(stale).toEqual([true, true, true, true, false]);
  });

  it("parses the kinds and ids, and drops anything that is not a string", () => {
    expect(
      parseTouched({ entity: "home", kinds: ["item", 3], ids: ["a", null] }),
    ).toEqual({ kinds: ["item"], ids: ["a"] });
    expect(parseTouched({ entity: "home" })).toEqual({ kinds: [], ids: [] });
  });
});

describe("useRealtimeSync home bursts", () => {
  function mounted() {
    const client = new QueryClient();
    const invalidate = vi.spyOn(client, "invalidateQueries");
    const wrapper = ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    );
    const { unmount } = renderHook(() => useRealtimeSync(), { wrapper });
    return { client, invalidate, unmount, send: handlers.at(-1) };
  }

  it("merges 40 home events inside one window into one invalidation", () => {
    const { invalidate, send } = mounted();

    for (let i = 0; i < 40; i++) {
      send?.({ entity: "home", kinds: ["item"], ids: [`i${i}`] });
      vi.advanceTimersByTime(5);
    }
    expect(invalidate).not.toHaveBeenCalled();
    vi.advanceTimersByTime(HOME_WINDOW_MS);

    expect(invalidate).toHaveBeenCalledTimes(1);
  });

  it("runs one invalidation per burst when bursts are a second apart", () => {
    const { invalidate, send } = mounted();

    send?.({ entity: "home", kinds: [], ids: [] });
    send?.({ entity: "home", kinds: [], ids: [] });
    vi.advanceTimersByTime(1000);
    send?.({ entity: "home", kinds: [], ids: [] });
    vi.advanceTimersByTime(1000);

    expect(invalidate).toHaveBeenCalledTimes(2);
  });

  it("refetches other entities at once", () => {
    const { invalidate, send } = mounted();

    send?.({ entity: "tokens" });

    expect(invalidate).toHaveBeenCalled();
  });

  it("keeps a stale query's data while its refetch runs", () => {
    const { client, send } = mounted();
    const key = ["/api/v1/home/tasks"];
    client.setQueryData(key, { ok: true });
    const observer = new QueryObserver(client, {
      queryKey: key,
      queryFn: () => new Promise(() => {}),
      staleTime: Number.POSITIVE_INFINITY,
    });
    const stop = observer.subscribe(() => {});

    send?.({ entity: "home" });
    vi.advanceTimersByTime(HOME_WINDOW_MS);

    const now = observer.getCurrentResult();
    expect(now.isFetching).toBe(true);
    expect(now.isPending).toBe(false);
    expect(now.data).toEqual({ ok: true });
    stop();
  });

  it("flushes a pending home invalidation when the page unmounts", () => {
    const { invalidate, send, unmount } = mounted();

    send?.({ entity: "home" });
    unmount();
    expect(invalidate).toHaveBeenCalledTimes(1);
    vi.advanceTimersByTime(HOME_WINDOW_MS * 2);

    expect(invalidate).toHaveBeenCalledTimes(1);
  });

  it("does not invalidate on unmount when nothing is pending", () => {
    const { invalidate, unmount } = mounted();

    unmount();

    expect(invalidate).not.toHaveBeenCalled();
  });
});
