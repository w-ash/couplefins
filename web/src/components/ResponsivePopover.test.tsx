import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useRef, useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { mockMediaQueries } from "@/test/home-table/media-queries";
import { MenuItem } from "./MenuItem";
import { placeSurface, ResponsivePopover } from "./ResponsivePopover";

const VIEWPORT = { width: 1000, height: 800 };
const SURFACE = { width: 200, height: 100 };

function rect(left: number, top: number, width = 80, height = 32): DOMRect {
  return DOMRect.fromRect({ x: left, y: top, width, height });
}

describe("placeSurface", () => {
  it("opens below the anchor's start, 6 px away", () => {
    expect(
      placeSurface(rect(100, 100), SURFACE, "bottom", "start", 6, VIEWPORT),
    ).toEqual({ top: 138, left: 100 });
  });

  it("flips above when below would cross the bottom edge", () => {
    expect(
      placeSurface(rect(100, 700), SURFACE, "bottom", "start", 6, VIEWPORT),
    ).toEqual({ top: 594, left: 100 });
  });

  it("flips below when above would cross the top edge", () => {
    expect(
      placeSurface(rect(100, 20), SURFACE, "top", "start", 6, VIEWPORT),
    ).toEqual({ top: 58, left: 100 });
  });

  it("covers the anchor when neither side fits, and is whole", () => {
    const tall = { width: 200, height: 790 };
    expect(
      placeSurface(rect(100, 400), tall, "bottom", "start", 6, VIEWPORT).top,
    ).toBe(8);
  });

  it("lines up with the anchor's end when its start would cross the right edge", () => {
    expect(
      placeSurface(rect(900, 100), SURFACE, "bottom", "start", 6, VIEWPORT)
        .left,
    ).toBe(780);
  });

  it("lines up with the anchor's start when its end would cross the left edge", () => {
    expect(
      placeSurface(rect(10, 100), SURFACE, "bottom", "end", 6, VIEWPORT).left,
    ).toBe(10);
  });

  it("centers on the anchor, clamped inside the viewport", () => {
    expect(
      placeSurface(rect(400, 300), SURFACE, "top", "center", 8, VIEWPORT),
    ).toEqual({ top: 192, left: 340 });
    expect(
      placeSurface(rect(0, 300), SURFACE, "top", "center", 8, VIEWPORT).left,
    ).toBe(8);
  });

  it("goes to the right, and flips left at the right edge", () => {
    expect(
      placeSurface(rect(100, 300), SURFACE, "right", "center", 8, VIEWPORT),
    ).toEqual({ top: 266, left: 188 });
    expect(
      placeSurface(rect(900, 300), SURFACE, "right", "center", 8, VIEWPORT)
        .left,
    ).toBe(692);
  });
});

function GroupMenu({ onPick = () => {} }: { onPick?: (v: string) => void }) {
  const [group, setGroup] = useState("Status");
  return (
    <ResponsivePopover role="menu" title="Group" trigger={`Group: ${group}`}>
      {() =>
        ["Project", "Status", "Who"].map((choice) => (
          <MenuItem
            key={choice}
            checked={choice === group}
            onSelect={() => {
              setGroup(choice);
              onPick(choice);
            }}
          >
            {choice}
          </MenuItem>
        ))
      }
    </ResponsivePopover>
  );
}

describe("ResponsivePopover as a menu", () => {
  it("names its popup kind on the trigger", () => {
    render(<GroupMenu />);
    expect(
      screen.getByRole("button", { name: "Group: Status" }),
    ).toHaveAttribute("aria-haspopup", "menu");
  });

  it("opens in a portal outside the trigger's box, focused on the checked item", async () => {
    const user = userEvent.setup();
    const { container } = render(<GroupMenu />);
    await user.click(screen.getByRole("button", { name: "Group: Status" }));
    const menu = screen.getByRole("menu", { name: "Group" });
    expect(container.contains(menu)).toBe(false);
    expect(menu.parentElement).toBe(document.body);
    expect(menu).toHaveClass(
      "fixed",
      "z-50",
      "p-1",
      "max-w-80",
      "dark:border-input",
    );
    expect(screen.getByRole("menuitemradio", { name: "Status" })).toHaveFocus();
  });

  it("moves with the arrows (wrapping), Home, End and a first letter", async () => {
    const user = userEvent.setup();
    render(<GroupMenu />);
    await user.click(screen.getByRole("button", { name: "Group: Status" }));
    const item = (name: string) => screen.getByRole("menuitemradio", { name });
    await user.keyboard("{ArrowDown}");
    expect(item("Who")).toHaveFocus();
    await user.keyboard("{ArrowDown}");
    expect(item("Project")).toHaveFocus();
    await user.keyboard("{ArrowUp}");
    expect(item("Who")).toHaveFocus();
    await user.keyboard("{Home}");
    expect(item("Project")).toHaveFocus();
    await user.keyboard("{End}");
    expect(item("Who")).toHaveFocus();
    await user.keyboard("s");
    expect(item("Status")).toHaveFocus();
  });

  it("chooses with Enter, closes, and returns focus to the trigger", async () => {
    const user = userEvent.setup();
    const onPick = vi.fn();
    render(<GroupMenu onPick={onPick} />);
    await user.click(screen.getByRole("button", { name: "Group: Status" }));
    await user.keyboard("{ArrowDown}{Enter}");
    expect(onPick).toHaveBeenCalledWith("Who");
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Group: Who" })).toHaveFocus();
  });

  it("closes on Escape, refocuses the trigger, and stops the key there", async () => {
    const user = userEvent.setup();
    const onOuterKey = vi.fn();
    render(
      // biome-ignore lint/a11y/noStaticElementInteractions: listens for a key that must not arrive.
      <div onKeyDown={onOuterKey}>
        <GroupMenu />
      </div>,
    );
    await user.click(screen.getByRole("button", { name: "Group: Status" }));
    onOuterKey.mockClear();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Group: Status" })).toHaveFocus();
    expect(onOuterKey).not.toHaveBeenCalled();
  });

  it("closes on Tab with focus back on the trigger, so the Tab moves on from there", async () => {
    const user = userEvent.setup();
    render(<GroupMenu />);
    const trigger = screen.getByRole("button", { name: "Group: Status" });
    await user.click(trigger);
    fireEvent.keyDown(screen.getByRole("menuitemradio", { name: "Status" }), {
      key: "Tab",
    });
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();
  });

  it("opens from the trigger with the Down arrow", async () => {
    const user = userEvent.setup();
    render(<GroupMenu />);
    screen.getByRole("button", { name: "Group: Status" }).focus();
    await user.keyboard("{ArrowDown}");
    expect(screen.getByRole("menu")).toBeInTheDocument();
  });

  it("closes on a click outside, but not on a click inside its portal", async () => {
    const user = userEvent.setup();
    render(
      <>
        <GroupMenu />
        <p>Elsewhere</p>
      </>,
    );
    await user.click(screen.getByRole("button", { name: "Group: Status" }));
    fireEvent.mouseDown(screen.getByRole("menu"));
    expect(screen.getByRole("menu")).toBeInTheDocument();
    fireEvent.mouseDown(screen.getByText("Elsewhere"));
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
  });
});

function Rename({ initial }: { initial: boolean }) {
  const ref = useRef<HTMLInputElement>(null);
  return (
    <ResponsivePopover
      trigger="Rename"
      title="Rename the view"
      initialFocus={initial ? ref : undefined}
    >
      {() => (
        <>
          <button type="button">Clear</button>
          <input ref={ref} aria-label="Name" />
        </>
      )}
    </ResponsivePopover>
  );
}

describe("ResponsivePopover as a dialog", () => {
  it("focuses its first control, or initialFocus when given", async () => {
    const user = userEvent.setup();
    const { unmount } = render(<Rename initial={false} />);
    await user.click(screen.getByRole("button", { name: "Rename" }));
    expect(
      screen.getByRole("dialog", { name: "Rename the view" }),
    ).toBeVisible();
    expect(screen.getByRole("button", { name: "Clear" })).toHaveFocus();
    unmount();

    render(<Rename initial />);
    await user.click(screen.getByRole("button", { name: "Rename" }));
    expect(screen.getByRole("textbox", { name: "Name" })).toHaveFocus();
  });

  it("closes as Tab leaves its last control or Shift+Tab its first", async () => {
    const user = userEvent.setup();
    render(
      <ResponsivePopover trigger="Rename" title="Rename the view">
        {() => (
          <>
            <input aria-label="Name" />
            <button type="button">Save</button>
          </>
        )}
      </ResponsivePopover>,
    );
    const trigger = screen.getByRole("button", { name: "Rename" });
    await user.click(trigger);
    await user.keyboard("{Shift>}{Tab}{/Shift}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();

    await user.click(trigger);
    screen.getByRole("button", { name: "Save" }).focus();
    fireEvent.keyDown(screen.getByRole("button", { name: "Save" }), {
      key: "Tab",
    });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("mounts inside the modal dialog that holds its trigger", async () => {
    const user = userEvent.setup();
    render(
      <dialog open>
        <ResponsivePopover trigger="Pick" title="Pick a date">
          {() => <button type="button">Today</button>}
        </ResponsivePopover>
      </dialog>,
    );
    await user.click(screen.getByRole("button", { name: "Pick" }));
    expect(
      screen.getByRole("dialog", { name: "Pick a date" }).parentElement,
    ).toBe(document.querySelector("dialog"));
  });
});

describe("ResponsivePopover on a phone", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("shows a menu as a bottom sheet, focused on its checked item", async () => {
    mockMediaQueries((query) => query.includes("max-width"));
    const user = userEvent.setup();
    render(<GroupMenu />);
    await user.click(screen.getByRole("button", { name: "Group: Status" }));
    const menu = screen.getByRole("menu", { name: "Group" });
    expect(menu.closest("dialog")).toHaveAttribute("open");
    expect(screen.getByRole("menuitemradio", { name: "Status" })).toHaveFocus();
  });

  it("tells the phone's Back, as Escape, from a press on the backdrop", async () => {
    mockMediaQueries((query) => query.includes("max-width"));
    const user = userEvent.setup();
    const onClose = vi.fn();
    render(
      <ResponsivePopover trigger="Due" onClose={onClose}>
        {() => <input />}
      </ResponsivePopover>,
    );
    const trigger = screen.getByRole("button", { name: "Due" });
    for (const [closes, escaped] of [
      [new Event("cancel", { cancelable: true }), true],
      [new Event("click", { bubbles: true }), false],
    ] as const) {
      await user.click(trigger);
      fireEvent(document.querySelector("dialog") as Element, closes);
      expect(document.querySelector("dialog")).toBeNull();
      expect(onClose).toHaveBeenLastCalledWith(escaped);
      expect(trigger).toHaveFocus();
    }
  });
});

describe("ResponsivePopover regressions", () => {
  it("moves ArrowUp from the menu surface to the last item, ArrowDown to the first", async () => {
    const user = userEvent.setup();
    render(<GroupMenu />);
    await user.click(screen.getByRole("button", { name: "Group: Status" }));
    const menu = screen.getByRole("menu");
    menu.focus();
    fireEvent.keyDown(menu, { key: "ArrowUp" });
    expect(screen.getByRole("menuitemradio", { name: "Who" })).toHaveFocus();
    menu.focus();
    fireEvent.keyDown(menu, { key: "ArrowDown" });
    expect(
      screen.getByRole("menuitemradio", { name: "Project" }),
    ).toHaveFocus();
  });

  it("closes as Tab leaves the last control Tab reaches, past unchecked radios and tabindex -1", async () => {
    const user = userEvent.setup();
    render(
      <ResponsivePopover trigger="Due" title="Change the date">
        {() => (
          <>
            <input aria-label="Why" />
            <input type="radio" name="kind" aria-label="Due" defaultChecked />
            <input type="radio" name="kind" aria-label="Starts" />
            <button type="button" tabIndex={-1}>
              Hidden from Tab
            </button>
          </>
        )}
      </ResponsivePopover>,
    );
    await user.click(screen.getByRole("button", { name: "Due" }));
    const due = screen.getByRole("radio", { name: "Due" });
    due.focus();
    fireEvent.keyDown(due, { key: "Tab" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("stays open on a press inside a popover nested in its body", async () => {
    const user = userEvent.setup();
    render(
      <>
        <ResponsivePopover trigger="Filter" title="Filter">
          {() => (
            <ResponsivePopover trigger="Status" title="Pick a status">
              {() => <button type="button">Waiting</button>}
            </ResponsivePopover>
          )}
        </ResponsivePopover>
        <p>Elsewhere</p>
      </>,
    );
    await user.click(screen.getByRole("button", { name: "Filter" }));
    await user.click(screen.getByRole("button", { name: "Status" }));
    fireEvent.mouseDown(screen.getByRole("button", { name: "Waiting" }));
    expect(screen.getByRole("dialog", { name: "Filter" })).toBeInTheDocument();
    fireEvent.mouseDown(screen.getByText("Elsewhere"));
    expect(
      screen.queryByRole("dialog", { name: "Filter" }),
    ).not.toBeInTheDocument();
  });

  it("leaves no item highlighted once the pointer leaves it, and the arrows start over", async () => {
    const user = userEvent.setup();
    render(<GroupMenu />);
    await user.click(screen.getByRole("button", { name: "Group: Status" }));
    const who = screen.getByRole("menuitemradio", { name: "Who" });
    fireEvent.pointerMove(who, { pointerType: "mouse" });
    expect(who).toHaveFocus();
    fireEvent.pointerLeave(who);
    expect(screen.getByRole("menu")).toHaveFocus();
    await user.keyboard("{ArrowDown}");
    expect(
      screen.getByRole("menuitemradio", { name: "Project" }),
    ).toHaveFocus();
  });
});

it("describes its trigger by its tooltip, and focus returns to the trigger as without one", async () => {
  const user = userEvent.setup();
  render(
    <ResponsivePopover
      role="menu"
      trigger="Sort"
      tooltip="Drag, or press for a menu"
    >
      {() => <MenuItem onSelect={() => {}}>Due</MenuItem>}
    </ResponsivePopover>,
  );
  const trigger = screen.getByRole("button", { name: "Sort" });
  expect(trigger).toHaveAccessibleDescription("Drag, or press for a menu");
  await user.click(trigger);
  await user.click(screen.getByRole("menuitem", { name: "Due" }));
  expect(trigger).toHaveFocus();
});

it("opens a menu on ArrowDown, but not with Alt, which a shortcut may take", () => {
  render(
    <ResponsivePopover role="menu" trigger="Sort">
      {() => <MenuItem onSelect={() => {}}>Due</MenuItem>}
    </ResponsivePopover>,
  );
  const trigger = screen.getByRole("button", { name: "Sort" });
  fireEvent.keyDown(trigger, { key: "ArrowDown", altKey: true });
  expect(screen.queryByRole("menu")).toBeNull();
  fireEvent.keyDown(trigger, { key: "ArrowDown" });
  expect(screen.getByRole("menu")).toBeInTheDocument();
});
