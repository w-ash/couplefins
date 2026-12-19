import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter, useLocation } from "react-router";
import { describe, expect, it } from "vitest";
import { useDateRange } from "@/lib/date-range";
import { useSetMonthParams } from "@/lib/format";
import { useTransactionFilters } from "@/lib/transaction-filters";
import { useEnumParam } from "./useEnumParam";
import { useSearchParam, useSearchParamList } from "./useSearchParam";

function at(url: string) {
  return ({ children }: { children: ReactNode }) => (
    <MemoryRouter initialEntries={[url]}>{children}</MemoryRouter>
  );
}

function useSort() {
  const [sort, setSort] = useSearchParam("sort", "order");
  return { sort, setSort, search: useLocation().search };
}

describe("useSearchParam", () => {
  it("reads the param, or the default when it is absent", () => {
    expect(
      renderHook(useSort, { wrapper: at("/?sort=due") }).result.current.sort,
    ).toBe("due");
    expect(renderHook(useSort, { wrapper: at("/") }).result.current.sort).toBe(
      "order",
    );
  });

  it("writes the param and keeps the others", () => {
    const { result } = renderHook(useSort, { wrapper: at("/?view=mine") });
    act(() => result.current.setSort("due"));
    expect(result.current.sort).toBe("due");
    expect(result.current.search).toBe("?view=mine&sort=due");
  });

  it("deletes the param for the default or null", () => {
    const { result } = renderHook(useSort, {
      wrapper: at("/?sort=due&view=mine"),
    });
    act(() => result.current.setSort("order"));
    expect(result.current.search).toBe("?view=mine");
    act(() => result.current.setSort("due"));
    act(() => result.current.setSort(null));
    expect(result.current.search).toBe("?view=mine");
  });
});

function useViewAndSort() {
  const [, setView] = useSearchParam("view");
  const [, setSort] = useSearchParam("sort");
  return { setView, setSort, search: useLocation().search };
}

describe("useSearchParam, several writes in one handler", () => {
  it("lands two keys written in one tick", () => {
    const { result } = renderHook(useViewAndSort, { wrapper: at("/?q=roof") });
    act(() => {
      result.current.setView("mine");
      result.current.setSort("due");
    });
    expect(result.current.search).toBe("?q=roof&view=mine&sort=due");
  });

  it("keeps a write made before an await when the handler writes again after it", async () => {
    const { result } = renderHook(useViewAndSort, { wrapper: at("/?q=roof") });
    const { setView, setSort } = result.current;
    await act(async () => {
      setView("mine");
      await new Promise((done) => setTimeout(done, 0));
      setSort("due");
    });
    expect(result.current.search).toBe("?q=roof&view=mine&sort=due");
  });
});

const tick = () => new Promise((done) => setTimeout(done, 0));

function useEveryWriter() {
  const [, setView] = useSearchParam("view");
  const setMonth = useSetMonthParams();
  const { setDateRange } = useDateRange();
  const { setTags } = useTransactionFilters([], new Map(), null);
  return { setView, setMonth, setDateRange, setTags, ...useLocation() };
}

describe("one writer for every URL hook", () => {
  it("lands a Money hook's write and a useSearchParam write, in either order, across an await", async () => {
    const { result } = renderHook(useEveryWriter, { wrapper: at("/?q=roof") });
    const { setView, setMonth } = result.current;
    await act(async () => {
      setMonth({ year: 2026, month: 3 });
      await tick();
      setView("mine");
    });
    expect(result.current.search).toBe("?q=roof&year=2026&month=3&view=mine");

    await act(async () => {
      setView("all");
      await tick();
      setMonth({ year: 2026, month: 4 });
    });
    expect(result.current.search).toBe("?q=roof&year=2026&month=4&view=all");
  });

  it("lands writes from three Money hooks and useSearchParam in one tick", () => {
    const { result } = renderHook(useEveryWriter, { wrapper: at("/") });
    act(() => {
      result.current.setTags(["discuss", "trip"]);
      result.current.setDateRange({
        startDate: "2026-01-01",
        endDate: "2026-03-31",
      });
      result.current.setView("mine");
    });
    expect(result.current.search).toBe(
      "?tag=discuss&tag=trip&startDate=2026-01-01&endDate=2026-03-31&view=mine",
    );
  });

  it("keeps the month writer's history push", () => {
    const { result } = renderHook(
      () => ({ setMonth: useSetMonthParams(), key: useLocation().key }),
      { wrapper: at("/") },
    );
    const before = result.current.key;
    act(() => result.current.setMonth({ year: 2026, month: 5 }));
    expect(result.current.key).not.toBe(before);
  });
});

function useFilters() {
  const [filters, setFilters] = useSearchParamList("filter");
  const [, setSort] = useSearchParam("sort");
  return { filters, setFilters, setSort, search: useLocation().search };
}

describe("useSearchParamList", () => {
  it("reads every value of a repeated param, or none", () => {
    expect(
      renderHook(useFilters, {
        wrapper: at("/?filter=status:open&filter=who:alice"),
      }).result.current.filters,
    ).toEqual(["status:open", "who:alice"]);
    expect(
      renderHook(useFilters, { wrapper: at("/") }).result.current.filters,
    ).toEqual([]);
  });

  it("replaces the values, keeps other params, and deletes the param for an empty list", () => {
    const { result } = renderHook(useFilters, {
      wrapper: at("/?filter=status:open&view=mine"),
    });
    act(() => result.current.setFilters(["who:bob", "status:open"]));
    expect(result.current.search).toBe(
      "?view=mine&filter=who%3Abob&filter=status%3Aopen",
    );
    act(() => result.current.setFilters([]));
    expect(result.current.search).toBe("?view=mine");
  });

  it("lands with a useSearchParam write in one handler", () => {
    const { result } = renderHook(useFilters, { wrapper: at("/") });
    act(() => {
      result.current.setFilters(["who:alice"]);
      result.current.setSort("due");
    });
    expect(result.current.search).toBe("?filter=who%3Aalice&sort=due");
  });
});

describe("useEnumParam", () => {
  const SCOPES = new Set(["all", "shared"] as const);

  it("falls back to the default for a value outside the set", () => {
    const { result } = renderHook(() => useEnumParam("scope", SCOPES, "all"), {
      wrapper: at("/?scope=other"),
    });
    expect(result.current[0]).toBe("all");
  });

  it("reads and writes a value in the set", () => {
    const { result } = renderHook(() => useEnumParam("scope", SCOPES, "all"), {
      wrapper: at("/?scope=shared"),
    });
    expect(result.current[0]).toBe("shared");
    act(() => result.current[1]("all"));
    expect(result.current[0]).toBe("all");
  });
});
