import { act, fireEvent, render, screen } from "@testing-library/react";
import { Trash2, X } from "lucide-react";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { useKeyboardShortcut } from "@/hooks/useKeyboardShortcut";
import { IconButton } from "./IconButton";
import { ResponsivePopover } from "./ResponsivePopover";

/** A panel that closes on Escape from the window, as the chat panel does. */
function Panel({ onClose }: { onClose: () => void }) {
  useKeyboardShortcut(["Escape"], onClose, { inFields: true });
  return <IconButton label="Close the chat" icon={X} onClick={onClose} />;
}

describe("IconButton", () => {
  it("is named by its label and carries no native title", () => {
    render(<IconButton label="Delete the note" icon={Trash2} />);
    const button = screen.getByRole("button", { name: "Delete the note" });
    expect(button).not.toHaveAttribute("title");
    expect(button).not.toHaveAccessibleDescription();
  });

  it("shows its label as a tooltip on keyboard focus", () => {
    render(<IconButton label="Delete the note" icon={Trash2} />);
    const button = screen.getByRole("button", { name: "Delete the note" });
    act(() => button.focus());
    expect(screen.getByRole("tooltip")).toHaveTextContent("Delete the note");
  });

  it("shows other words when given, describing the button", () => {
    render(
      <IconButton
        label="Row height: Compact"
        tooltip="Change the row height"
        icon={Trash2}
      />,
    );
    const button = screen.getByRole("button", { name: "Row height: Compact" });
    expect(button).toHaveAccessibleDescription("Change the row height");
    act(() => button.focus());
    expect(screen.getByRole("tooltip")).toHaveTextContent(
      "Change the row height",
    );
  });

  it("keeps its own focus handler", () => {
    let focused = false;
    render(
      <IconButton
        label="Delete the note"
        icon={Trash2}
        onFocus={() => {
          focused = true;
        }}
      />,
    );
    act(() => screen.getByRole("button").focus());
    expect(focused).toBe(true);
  });
});

describe("Escape on a focused icon button", () => {
  it("hides its tooltip first, and closes the chat panel on the second press", () => {
    const onClose = vi.fn();
    render(<Panel onClose={onClose} />);
    const button = screen.getByRole("button", { name: "Close the chat" });
    act(() => button.focus());
    fireEvent.keyDown(button, { key: "Escape" });
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
    expect(onClose).not.toHaveBeenCalled();
    fireEvent.keyDown(button, { key: "Escape" });
    expect(onClose).toHaveBeenCalledOnce();
  });

  it("hides its tooltip first, and closes the popover holding it on the second press", () => {
    render(
      <ResponsivePopover trigger="Columns" title="Columns">
        {() => <IconButton label="Delete the view" icon={Trash2} />}
      </ResponsivePopover>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Columns" }));
    const button = screen.getByRole("button", { name: "Delete the view" });
    act(() => button.focus());
    fireEvent.keyDown(button, { key: "Escape" });
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
    expect(screen.getByRole("dialog", { name: "Columns" })).toBeInTheDocument();
    fireEvent.keyDown(button, { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: "Columns" })).toBeNull();
  });
});

describe("IconButton with to", () => {
  it("is a link with the label as its name", () => {
    render(
      <MemoryRouter>
        <IconButton label="Open the page" icon={Trash2} to="/home/tasks/1" />
      </MemoryRouter>,
    );
    expect(screen.getByRole("link", { name: "Open the page" })).toHaveAttribute(
      "href",
      "/home/tasks/1",
    );
  });

  it("is a disabled button, not a link, while disabled or pending", () => {
    render(
      <MemoryRouter>
        <IconButton label="Open the page" icon={Trash2} to="/a" disabled />
        <IconButton label="Saving" icon={Trash2} to="/b" pending />
      </MemoryRouter>,
    );
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Open the page" }),
    ).toBeDisabled();
    expect(screen.getByRole("button", { name: "Saving" })).toBeDisabled();
  });

  it("keeps its other props, as a click handler", () => {
    const onClick = vi.fn();
    render(
      <MemoryRouter>
        <IconButton
          label="Open the page"
          icon={Trash2}
          to="/a"
          onClick={onClick}
        />
      </MemoryRouter>,
    );
    fireEvent.click(screen.getByRole("link", { name: "Open the page" }));
    expect(onClick).toHaveBeenCalledOnce();
  });
});
