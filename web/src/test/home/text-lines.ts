import { afterEach, beforeEach, type MockInstance, vi } from "vitest";

/** The line height the fake layout gives every `div`, in px. */
export const LINE = 20;

/**
 * Gives each test of the file a layout jsdom lacks: a 20 px line on every `div`, and a
 * height of `lines()` lines on every paragraph.
 */
export function fakeTextLines(lines: () => number) {
  let height: MockInstance | undefined;
  const style = document.createElement("style");
  style.textContent = `div { line-height: ${LINE}px; }`;
  beforeEach(() => {
    height = vi
      .spyOn(HTMLElement.prototype, "offsetHeight", "get")
      .mockImplementation(function (this: HTMLElement) {
        return this instanceof HTMLParagraphElement ? lines() * LINE : 0;
      });
    document.head.append(style);
  });
  afterEach(() => {
    height?.mockRestore();
    style.remove();
  });
}
