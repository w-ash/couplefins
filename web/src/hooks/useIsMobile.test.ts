import { renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { mockMediaQueries } from "@/test/home-table/media-queries";
import { useIsMobile } from "./useIsMobile";

/** Answer each max-width query as a window this wide would. */
const windowOf = (width: number) =>
  mockMediaQueries(
    (query) => width <= Number(/max-width:\s*(\d+)px/.exec(query)?.[1]),
  );

describe("useIsMobile", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it.each([
    [375, true],
    [700, true],
    [767, true],
    [768, false],
    [1280, false],
  ])("at %i px is %s, matching the layout's md breakpoint", (width, mobile) => {
    windowOf(width);
    expect(renderHook(() => useIsMobile()).result.current).toBe(mobile);
  });
});
