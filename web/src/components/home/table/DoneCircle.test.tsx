import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { DoneCircle } from "./DoneCircle";

describe("DoneCircle", () => {
  it("is named for what a press does, with no pressed state", () => {
    const { rerender } = render(
      <DoneCircle
        size={18}
        done={false}
        title="Fix the gate"
        onToggle={() => {}}
      />,
    );
    const open = screen.getByRole("button", {
      name: "Mark done: Fix the gate",
    });
    expect(open).not.toHaveAttribute("aria-pressed");
    rerender(
      <DoneCircle size={18} done title="Fix the gate" onToggle={() => {}} />,
    );
    expect(
      screen.getByRole("button", { name: "Open again: Fix the gate" }),
    ).not.toHaveAttribute("aria-pressed");
  });

  it("toggles on a press", async () => {
    const onToggle = vi.fn();
    render(
      <DoneCircle
        size={24}
        done={false}
        title="Fix the gate"
        onToggle={onToggle}
      />,
    );
    await userEvent.click(screen.getByRole("button"));
    expect(onToggle).toHaveBeenCalledOnce();
  });

  it("marks a saving toggle busy and keeps its look", () => {
    render(
      <DoneCircle
        size={18}
        done
        pending
        title="Fix the gate"
        onToggle={() => {}}
      />,
    );
    const button = screen.getByRole("button", {
      name: "Open again: Fix the gate",
    });
    expect(button).toHaveAttribute("aria-busy", "true");
    expect(button.firstElementChild).toHaveClass(
      "bg-primary",
      "border-primary",
    );
  });

  it.each([
    [18, "slot", "size-6", "size-4.5", "size-3"],
    [24, "slot", "size-7", "size-6", "size-4"],
    [18, "touch", "size-11", "size-4.5", "size-3"],
    [24, "touch", "size-11", "size-6", "size-4"],
  ] as const)(
    "at %i in a %s hit area: button %s, circle %s, check %s",
    (size, hit, button, circle, check) => {
      render(
        <DoneCircle
          size={size}
          hit={hit}
          done={false}
          title="Fix the gate"
          onToggle={() => {}}
        />,
      );
      const el = screen.getByRole("button");
      expect(el).toHaveClass(button, "rounded-full");
      const ring = el.firstElementChild as HTMLElement;
      expect(ring).toHaveClass(
        circle,
        "rounded-full",
        "border-[1.5px]",
        "border-muted-foreground",
      );
      expect(ring.querySelector("svg")).toHaveClass(
        check,
        "[stroke-width:3]",
        "text-primary",
      );
    },
  );

  it("draws the mark alone, hidden from assistive tech, without onToggle", () => {
    const { container } = render(
      <DoneCircle size={18} done={false} title="Fix the gate" />,
    );
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    expect(container.firstElementChild).toHaveAttribute("aria-hidden", "true");
    expect(container.firstElementChild).toHaveClass(
      "size-4.5",
      "border-muted-foreground",
      "border-dashed",
    );
  });

  it("darkens on hover when done", () => {
    render(
      <DoneCircle size={18} done title="Fix the gate" onToggle={() => {}} />,
    );
    expect(screen.getByRole("button").firstElementChild).toHaveClass(
      "group-hover:bg-primary-hover",
      "group-hover:border-primary-hover",
    );
  });
});
