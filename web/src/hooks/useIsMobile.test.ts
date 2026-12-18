import { renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { useIsMobile } from "./useIsMobile";

/** Answer each max-width query as a window this wide would. */
function windowOf(width: number) {
  vi.spyOn(window, "matchMedia").mockImplementation(
    (query: string) =>
      ({
        matches: width <= Number(/max-width:\s*(\d+)px/.exec(query)?.[1]),
        media: query,
        addEventListener: () => {},
        removeEventListener: () => {},
      }) as unknown as MediaQueryList,
  );
}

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
