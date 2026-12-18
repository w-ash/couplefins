import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { useRealtimeSync } from "./useRealtimeSync";

const handlers: ((data: Record<string, unknown>) => void)[] = [];
vi.mock("@/lib/event-source", () => ({
  subscribe: (handler: (data: Record<string, unknown>) => void) => {
    handlers.push(handler);
    return () => {};
  },
}));

describe("useRealtimeSync", () => {
  it("refetches every Work query, each record's history and the plan figures too, on a work event", () => {
    const client = new QueryClient();
    const keys = [
      ["/api/v1/work"],
      ["/api/v1/work/tracker"],
      ["/api/v1/work/records/abc/history"],
      ["/api/v1/ownership/areas"],
      ["/api/v1/ownership/items/abc/cost-lines"],
      ["/api/v1/house"],
    ];
    for (const key of keys) client.setQueryData(key, { ok: true });
    const wrapper = ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    );
    renderHook(() => useRealtimeSync(), { wrapper });

    for (const handler of handlers) handler({ entity: "work" });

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
      ["/api/v1/work/tracker"],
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
