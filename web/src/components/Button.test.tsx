import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Button } from "./Button";

describe("Button", () => {
  it("is 32 px tall from md up when compact, and 44 px below", () => {
    render(<Button size="compact">Add a task</Button>);
    expect(screen.getByRole("button", { name: "Add a task" })).toHaveClass(
      "min-h-11",
      "md:h-8",
      "md:min-h-0",
      "rounded-lg",
      "px-3",
      "text-sm",
      "gap-1.5",
    );
  });

  it("keeps its other sizes' 8 px gap", () => {
    render(
      <>
        <Button>Save</Button>
        <Button size="sm">Cancel</Button>
        <Button variant="quiet">Skip</Button>
      </>,
    );
    for (const name of ["Save", "Cancel", "Skip"]) {
      const button = screen.getByRole("button", { name });
      expect(button).toHaveClass("gap-2");
      expect(button).not.toHaveClass("gap-1.5");
    }
  });

  it("draws its focus ring's offset in the page color, not white", () => {
    render(<Button size="compact">Add a task</Button>);
    expect(screen.getByRole("button")).toHaveClass(
      "focus-visible:ring-offset-background",
    );
  });
});
