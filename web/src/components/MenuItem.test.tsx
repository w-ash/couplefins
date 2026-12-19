import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { Kbd } from "./Kbd";
import { MenuItem, MenuLabel, MenuSeparator } from "./MenuItem";

describe("MenuItem", () => {
  it("is a menuitem, or a menuitemradio when it has a checked state", () => {
    render(
      <div role="menu">
        <MenuItem onSelect={() => {}}>Fold all groups</MenuItem>
        <MenuItem checked onSelect={() => {}}>
          Project
        </MenuItem>
        <MenuItem checked={false} onSelect={() => {}}>
          Status
        </MenuItem>
      </div>,
    );
    expect(
      screen.getByRole("menuitem", { name: "Fold all groups" }),
    ).not.toHaveAttribute("aria-checked");
    expect(
      screen.getByRole("menuitemradio", { name: "Project" }),
    ).toHaveAttribute("aria-checked", "true");
    expect(
      screen.getByRole("menuitemradio", { name: "Status" }),
    ).toHaveAttribute("aria-checked", "false");
  });

  it("is 32 px tall from md up, 44 px below, out of the Tab order", () => {
    render(<MenuItem onSelect={() => {}}>Open</MenuItem>);
    const item = screen.getByRole("menuitem", { name: "Open" });
    expect(item).toHaveClass("min-h-11", "md:min-h-8", "rounded-md", "px-2");
    expect(item).toHaveAttribute("tabindex", "-1");
  });

  it("runs onSelect when chosen", async () => {
    const onSelect = vi.fn();
    render(<MenuItem onSelect={onSelect}>Open</MenuItem>);
    await userEvent.click(screen.getByRole("menuitem", { name: "Open" }));
    expect(onSelect).toHaveBeenCalledOnce();
  });

  it("keeps a disabled item focusable, says why, and ignores a choice", async () => {
    const onSelect = vi.fn();
    render(
      <MenuItem
        disabled
        description="Already first in Garden"
        detail={<Kbd>⌥ ↑</Kbd>}
        onSelect={onSelect}
      >
        Move up
      </MenuItem>,
    );
    const item = screen.getByRole("menuitem", { name: /Move up/ });
    expect(item).toHaveAttribute("aria-disabled", "true");
    expect(item).toBeEnabled();
    expect(item).toHaveTextContent("Already first in Garden");
    expect(item.querySelector("kbd")).toHaveTextContent("⌥ ↑");
    await userEvent.click(item);
    expect(onSelect).not.toHaveBeenCalled();
  });

  it("draws a section label and a separator", () => {
    render(
      <div role="menu">
        <MenuLabel>Group by</MenuLabel>
        <MenuSeparator />
      </div>,
    );
    expect(screen.getByText("Group by")).toHaveClass(
      "text-xs",
      "font-medium",
      "text-muted-foreground",
    );
    expect(screen.getByRole("separator")).toHaveClass("border-border-muted");
  });
});

describe("Kbd", () => {
  it("is a kbd element in the shared look", () => {
    render(<Kbd>/</Kbd>);
    const key = screen.getByText("/");
    expect(key.tagName).toBe("KBD");
    expect(key).toHaveClass("min-w-5", "rounded-md", "bg-muted", "text-xs");
  });

  it("fits a line of running text when inline", () => {
    render(<Kbd inline>⌘ Z</Kbd>);
    expect(screen.getByText("⌘ Z")).toHaveClass(
      "py-0",
      "align-top",
      "leading-[18px]",
    );
  });

  it("takes focus from a moving mouse without scrolling, so one highlight follows both", () => {
    render(
      <div role="menu">
        <MenuItem onSelect={() => {}}>Open</MenuItem>
        <MenuItem onSelect={() => {}}>Open the page</MenuItem>
      </div>,
    );
    const second = screen.getByRole("menuitem", { name: "Open the page" });
    const focus = vi.spyOn(second, "focus");
    screen.getByRole("menuitem", { name: "Open" }).focus();
    fireEvent.pointerMove(second, { pointerType: "mouse" });
    expect(second).toHaveFocus();
    expect(focus).toHaveBeenCalledWith({ preventScroll: true });
    expect(second).toHaveClass("focus:bg-muted", "focus:text-foreground");
    expect(second.className).not.toMatch(/hover:bg/);
  });

  it("leaves focus alone for a touch or pen pointer", () => {
    render(
      <div role="menu">
        <MenuItem onSelect={() => {}}>Open</MenuItem>
      </div>,
    );
    const item = screen.getByRole("menuitem", { name: "Open" });
    fireEvent.pointerMove(item, { pointerType: "touch" });
    fireEvent.pointerMove(item, { pointerType: "pen" });
    expect(item).not.toHaveFocus();
  });

  it("never takes focus from a text field in the same popover", () => {
    render(
      <div role="dialog">
        <input aria-label="Find a project" />
        <MenuItem onSelect={() => {}}>Garden</MenuItem>
      </div>,
    );
    const field = screen.getByRole("textbox", { name: "Find a project" });
    field.focus();
    fireEvent.pointerMove(screen.getByRole("menuitem", { name: "Garden" }), {
      pointerType: "mouse",
    });
    expect(field).toHaveFocus();
  });

  it("puts a plain item's label on the radio items' column", () => {
    render(<MenuItem onSelect={() => {}}>Fold all groups</MenuItem>);
    expect(
      screen.getByRole("menuitem", { name: "Fold all groups" }),
    ).toHaveClass("in-[[role=menu]:has([role=menuitemradio])]:pl-8");
  });

  it("gives a cut label its full words as a title", () => {
    render(
      <MenuItem onSelect={() => {}}>Replace the whole north fence</MenuItem>,
    );
    expect(screen.getByText("Replace the whole north fence")).toHaveAttribute(
      "title",
      "Replace the whole north fence",
    );
  });
});

describe("MenuItem size", () => {
  it("is a compact row by default and 56 px tall at every width for touch", () => {
    render(
      <>
        <MenuItem onSelect={() => {}}>Compact</MenuItem>
        <MenuItem onSelect={() => {}} size="touch">
          Touch
        </MenuItem>
      </>,
    );
    expect(screen.getByRole("menuitem", { name: "Compact" })).toHaveClass(
      "min-h-11",
      "md:min-h-8",
    );
    const touch = screen.getByRole("menuitem", { name: "Touch" });
    expect(touch).toHaveClass("min-h-14");
    expect(touch).not.toHaveClass("md:min-h-8");
  });
});
