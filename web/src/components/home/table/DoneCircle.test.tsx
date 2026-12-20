import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { DoneCircle } from "./DoneCircle";

const DONE = { label: "Mark done", run: () => {} };
const REOPEN = { label: "Reopen", run: () => {} };

describe("DoneCircle", () => {
  it("is named by the toggle's words as sent, with no pressed state", () => {
    const { rerender } = render(
      <DoneCircle size={18} done={false} title="Fix the gate" toggle={DONE} />,
    );
    expect(
      screen.getByRole("button", { name: "Mark done: Fix the gate" }),
    ).not.toHaveAttribute("aria-pressed");
    rerender(
      <DoneCircle size={18} done title="Fix the gate" toggle={REOPEN} />,
    );
    expect(
      screen.getByRole("button", { name: "Reopen: Fix the gate" }),
    ).not.toHaveAttribute("aria-pressed");
  });

  it("runs its toggle on a press", async () => {
    const run = vi.fn();
    render(
      <DoneCircle
        size={24}
        done={false}
        title="Fix the gate"
        toggle={{ label: "Mark done", run }}
      />,
    );
    await userEvent.click(screen.getByRole("button"));
    expect(run).toHaveBeenCalledOnce();
  });

  it("marks a saving toggle busy: faded at its size, with the progress cursor", () => {
    render(
      <DoneCircle
        size={18}
        done
        pending
        title="Fix the gate"
        toggle={REOPEN}
      />,
    );
    const button = screen.getByRole("button", {
      name: "Reopen: Fix the gate",
    });
    expect(button).toHaveAttribute("aria-busy", "true");
    expect(button).toHaveClass("cursor-progress", "size-6");
    expect(button.firstElementChild).toHaveClass(
      "bg-primary",
      "border-primary",
      "opacity-50",
      "size-4.5",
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
          toggle={DONE}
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

  it("draws the mark alone at 2 px dashed, hidden from assistive tech, without a toggle", () => {
    const { container } = render(
      <DoneCircle size={18} done={false} title="Fix the gate" />,
    );
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    // In the button's box, so every circle of a list lines up.
    const box = container.firstElementChild;
    expect(box).toHaveAttribute("aria-hidden", "true");
    expect(box).toHaveClass("size-6");
    const mark = box?.firstElementChild;
    expect(mark).toHaveClass(
      "size-4.5",
      "border-muted-foreground",
      "border-2",
      "border-dashed",
    );
    expect(mark).not.toHaveClass("border-[1.5px]");
  });

  it("darkens on hover when done", () => {
    render(<DoneCircle size={18} done title="Fix the gate" toggle={REOPEN} />);
    expect(screen.getByRole("button").firstElementChild).toHaveClass(
      "group-hover:bg-primary-hover",
      "group-hover:border-primary-hover",
    );
  });
});
