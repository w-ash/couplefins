import { afterEach, beforeEach, type MockInstance, vi } from "vitest";

/** The line height the fake layout gives every `div`, in px. */
export const LINE = 20;

/**
 * Gives each test of the file a layout jsdom lacks: a 20 px line on every `div`, and a
 * scroll height of `lines()` lines on every element.
 */
export function fakeTextLines(lines: () => number) {
  let height: MockInstance | undefined;
  const style = document.createElement("style");
  style.textContent = `div { line-height: ${LINE}px; }`;
  beforeEach(() => {
    height = vi
      .spyOn(HTMLElement.prototype, "scrollHeight", "get")
      .mockImplementation(() => lines() * LINE);
    document.head.append(style);
  });
  afterEach(() => {
    height?.mockRestore();
    style.remove();
  });
}
