import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ExpandChevron } from "./ExpandChevron";

const chevron = (expanded: boolean) =>
  render(<ExpandChevron expanded={expanded} />).container.firstElementChild;

describe("ExpandChevron", () => {
  it("points right while folded and down while open", () => {
    expect(chevron(false)).toHaveClass("lucide-chevron-down", "-rotate-90");
    expect(chevron(true)).not.toHaveClass("-rotate-90");
  });

  it("turns without motion under reduced motion, and is hidden from readers", () => {
    const el = chevron(true);
    expect(el).toHaveClass(
      "transition-transform",
      "motion-reduce:transition-none",
    );
    expect(el).toHaveAttribute("aria-hidden", "true");
  });
});
