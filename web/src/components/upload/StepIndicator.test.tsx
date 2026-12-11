import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { StepIndicator } from "./StepIndicator";

describe("StepIndicator", () => {
  it("names its three steps in a labelled nav", () => {
    render(<StepIndicator current={0} />);
    expect(
      screen.getByRole("navigation", { name: "Upload progress" }),
    ).toBeInTheDocument();
    expect(screen.getAllByRole("listitem").map((li) => li.textContent)).toEqual(
      ["Select file", "Preview", "Done"],
    );
  });

  it.each([0, 1, 2])("marks only step %i as current", (current) => {
    render(<StepIndicator current={current} />);
    const items = screen.getAllByRole("listitem");
    expect(items.filter((li) => li.getAttribute("aria-current"))).toEqual([
      items[current],
    ]);
  });

  it("says which steps are done", () => {
    render(<StepIndicator current={2} />);
    expect(screen.getAllByText("(done)")).toHaveLength(2);
  });
});
