import { act, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { mockMediaQueries } from "@/test/home-table/media-queries";
import { ProgressBar } from "./ProgressBar";

function reducedMotion(reduce: boolean) {
  mockMediaQueries((query) => reduce && query.includes("reduced-motion"));
}

function fill(container: HTMLElement) {
  return container.querySelector("[style]") as HTMLElement;
}

describe("ProgressBar", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("draws the small size at its percent at once, 6 px tall, with no tween", () => {
    reducedMotion(false);
    const { container } = render(<ProgressBar size="sm" pct={35} />);
    const bar = fill(container);
    expect(bar.style.width).toBe("35%");
    expect(bar).toHaveClass("h-1.5");
    expect(bar.parentElement).toHaveClass("bg-border");
    expect(bar.className).not.toContain("transition");
  });

  it("grows the default size from zero after mounting", async () => {
    reducedMotion(false);
    const { container } = render(<ProgressBar pct={60} />);
    const bar = fill(container);
    expect(bar.style.width).toBe("0%");
    expect(bar).toHaveClass("h-2", "transition-[width]");
    await act(() => new Promise(requestAnimationFrame));
    expect(bar.style.width).toBe("60%");
  });

  it("draws the default size at once under reduced motion", () => {
    reducedMotion(true);
    const { container } = render(<ProgressBar pct={60} />);
    const bar = fill(container);
    expect(bar.style.width).toBe("60%");
    expect(bar.className).not.toContain("transition");
  });

  it("caps the fill at 100%", () => {
    reducedMotion(true);
    const { container } = render(<ProgressBar pct={140} />);
    expect(fill(container).style.width).toBe("100%");
  });
});
