import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { mockMediaQueries } from "@/test/home-table/media-queries";
import { useMediaQuery } from "./useMediaQuery";

describe("useMediaQuery", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("answers the query and follows its changes", () => {
    const query = mockMediaQueries(() => false);
    const { result } = renderHook(() => useMediaQuery("(min-width: 1600px)"));
    expect(result.current).toBe(false);
    act(() => query.change(() => true));
    expect(result.current).toBe(true);
  });

  it("stops listening on unmount", () => {
    const query = mockMediaQueries(() => true);
    const { unmount } = renderHook(() => useMediaQuery("(min-width: 1600px)"));
    expect(query.listeners.size).toBe(1);
    unmount();
    expect(query.listeners.size).toBe(0);
  });
});
