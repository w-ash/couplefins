import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter, useLocation } from "react-router";
import { describe, expect, it } from "vitest";
import { useEnumParam } from "./useEnumParam";
import { useSearchParam } from "./useSearchParam";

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
