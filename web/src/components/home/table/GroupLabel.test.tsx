import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { GroupLabel, groupColorClasses } from "./GroupLabel";

describe("GroupLabel", () => {
  it("reads as the label and count once, and shows the count beside", () => {
    render(
      <GroupLabel
        label="Garden"
        count={12}
        color="chart-3"
        renderName={(name) => <button type="button">{name}</button>}
      />,
    );
    const fold = screen.getByRole("button", { name: "Garden, 12" });
    expect(fold).not.toHaveTextContent(/^Garden, 12.*12/);
    const shown = screen.getByText("12", { selector: "[aria-hidden]" });
    expect(fold).not.toContainElement(shown);
  });

  it("draws the swatch in the group's color", () => {
    const { container } = render(
      <GroupLabel label="Garden" count={3} color="chart-3" />,
    );
    expect(container.querySelector(".rounded-sm")).toHaveClass(
      "size-2.5",
      "bg-[var(--chart-3)]",
    );
  });

  it("shows Now for the current group", () => {
    render(<GroupLabel label="This week" count={2} color="primary" isNow />);
    expect(screen.getByText("Now")).toHaveClass("bg-primary");
  });

  it("carries its full label in a title, for when it is cut", () => {
    render(
      <GroupLabel label="Replace the north fence" count={1} color="chart-1" />,
    );
    expect(screen.getByTitle("Replace the north fence")).toHaveClass(
      "truncate",
    );
  });
});

describe("groupColorClasses", () => {
  it.each([
    ["chart-0", "bg-[var(--chart-0)]", "border-[var(--chart-0)]"],
    ["chart-11", "bg-[var(--chart-11)]", "border-[var(--chart-11)]"],
    ["primary", "bg-primary", "border-primary"],
    ["warning", "bg-warning", "border-warning"],
    ["destructive", "bg-destructive", "border-destructive"],
    ["neutral", "bg-placeholder", "border-placeholder"],
    ["chart-12", "bg-placeholder", "border-placeholder"],
    ["teal", "bg-placeholder", "border-placeholder"],
  ])("maps %s to %s and %s", (color, fill, border) => {
    expect(groupColorClasses(color)).toEqual({ fill, border });
  });
});
