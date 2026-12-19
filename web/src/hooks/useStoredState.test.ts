import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { readStored, useStoredState, writeStored } from "./useStoredState";

const KEY = "couplefins:test:stored";

afterEach(() => {
  localStorage.removeItem(KEY);
  vi.restoreAllMocks();
});

describe("useStoredState", () => {
  it("reads the default while nothing is stored", () => {
    const { result } = renderHook(() => useStoredState(KEY, "compact"));
    expect(result.current[0]).toBe("compact");
  });

  it("stores a string as it is and any other value as JSON", () => {
    const { result } = renderHook(() => useStoredState(KEY, "compact"));
    act(() => result.current[1]("comfortable"));
    expect(localStorage.getItem(KEY)).toBe("comfortable");

    const widths = renderHook(() => useStoredState(KEY, { title: 240 }));
    act(() => widths.result.current[1]({ title: 320 }));
    expect(localStorage.getItem(KEY)).toBe('{"title":320}');
    expect(widths.result.current[0]).toEqual({ title: 320 });
  });

  it("falls back to the default for bad JSON, another type, or a value the guard refuses", () => {
    localStorage.setItem(KEY, "{not json");
    expect(
      renderHook(() => useStoredState(KEY, [1])).result.current[0],
    ).toEqual([1]);
    localStorage.setItem(KEY, '"words"');
    expect(renderHook(() => useStoredState(KEY, 0)).result.current[0]).toBe(0);
    localStorage.setItem(KEY, "tall");
    const guarded = renderHook(() =>
      useStoredState(KEY, "compact", {
        valid: (v): v is "compact" | "comfortable" =>
          v === "compact" || v === "comfortable",
      }),
    );
    expect(guarded.result.current[0]).toBe("compact");
  });

  it("keeps every reader of a key in this tab in step", () => {
    const first = renderHook(() => useStoredState(KEY, 1));
    const second = renderHook(() => useStoredState(KEY, 1));
    act(() => first.result.current[1]((n) => n + 1));
    expect(second.result.current[0]).toBe(2);
    act(() => writeStored(KEY, null));
    expect(second.result.current[0]).toBe(1);
    expect(localStorage.getItem(KEY)).toBeNull();
  });

  it("returns the same object until the stored value changes", () => {
    localStorage.setItem(KEY, '{"hidden":{"due":true}}');
    const { result, rerender } = renderHook(() =>
      useStoredState(KEY, { hidden: {} }),
    );
    const before = result.current[0];
    rerender();
    expect(result.current[0]).toBe(before);
  });

  it("keeps session storage apart from local storage", () => {
    const { result } = renderHook(() =>
      useStoredState(KEY, 0, { storage: "session" }),
    );
    act(() => result.current[1](40));
    expect(sessionStorage.getItem(KEY)).toBe("40");
    expect(localStorage.getItem(KEY)).toBeNull();
    expect(readStored(KEY, 0)).toBe(0);
  });

  it("keeps a value for this page when the browser refuses storage", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    const { result } = renderHook(() => useStoredState(KEY, "compact"));
    act(() => result.current[1]("comfortable"));
    expect(result.current[0]).toBe("comfortable");
  });

  it("reads the last write when full storage refuses it", () => {
    localStorage.setItem(KEY, "compact");
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("full");
    });
    writeStored(KEY, "comfortable");
    expect(readStored(KEY, "compact")).toBe("comfortable");
    vi.restoreAllMocks();
    writeStored(KEY, "compact");
    expect(localStorage.getItem(KEY)).toBe("compact");
    expect(readStored(KEY, "comfortable")).toBe("compact");
  });
});
