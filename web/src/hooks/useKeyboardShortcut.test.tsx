import { fireEvent, render, screen } from "@testing-library/react";
import { useRef } from "react";
import { describe, expect, it, vi } from "vitest";
import { useKeyboardShortcut } from "./useKeyboardShortcut";

function Shell({
  onSlash,
  scoped = false,
  inFields = false,
  enabled = true,
}: {
  onSlash: () => void;
  scoped?: boolean;
  inFields?: boolean;
  enabled?: boolean;
}) {
  const scope = useRef<HTMLDivElement>(null);
  useKeyboardShortcut(["/"], onSlash, {
    enabled,
    inFields,
    scope: scoped ? scope : undefined,
  });
  return (
    <>
      <div ref={scope}>
        <button type="button">Inside</button>
        <input aria-label="Search this table" />
        <input type="checkbox" aria-label="Done" />
        <select aria-label="Owner">
          <option>Alice</option>
        </select>
        <p contentEditable data-testid="note" />
      </div>
      <button type="button">Outside</button>
    </>
  );
}

function CmdK({ onK }: { onK: () => void }) {
  useKeyboardShortcut(["cmd", "k"], onK);
  return null;
}

const press = (target: HTMLElement, key = "/") =>
  fireEvent.keyDown(target, { key });

describe("useKeyboardShortcut", () => {
  it("acts on the window and stops the key's default", () => {
    const onSlash = vi.fn();
    render(<Shell onSlash={onSlash} />);
    const event = new KeyboardEvent("keydown", { key: "/", cancelable: true });
    window.dispatchEvent(event);
    expect(onSlash).toHaveBeenCalledOnce();
    expect(event.defaultPrevented).toBe(true);
  });

  it("matches cmd as Meta or Ctrl", () => {
    const onK = vi.fn();
    render(<CmdK onK={onK} />);
    fireEvent.keyDown(window, { key: "k" });
    expect(onK).not.toHaveBeenCalled();
    fireEvent.keyDown(window, { key: "k", metaKey: true });
    fireEvent.keyDown(window, { key: "K", ctrlKey: true });
    expect(onK).toHaveBeenCalledTimes(2);
  });

  it("does nothing while disabled", () => {
    const onSlash = vi.fn();
    render(<Shell onSlash={onSlash} enabled={false} />);
    press(screen.getByRole("button", { name: "Inside" }));
    expect(onSlash).not.toHaveBeenCalled();
  });

  it("skips text fields, selects and editable content, but not a checkbox", () => {
    const onSlash = vi.fn();
    render(<Shell onSlash={onSlash} />);
    press(screen.getByRole("textbox", { name: "Search this table" }));
    press(screen.getByRole("combobox", { name: "Owner" }));
    press(screen.getByTestId("note"));
    expect(onSlash).not.toHaveBeenCalled();
    press(screen.getByRole("checkbox", { name: "Done" }));
    expect(onSlash).toHaveBeenCalledOnce();
  });

  it("acts in text fields with inFields", () => {
    const onSlash = vi.fn();
    render(<Shell onSlash={onSlash} inFields />);
    press(screen.getByRole("textbox", { name: "Search this table" }));
    expect(onSlash).toHaveBeenCalledOnce();
  });

  it("acts only inside its scope when given one", () => {
    const onSlash = vi.fn();
    render(<Shell onSlash={onSlash} scoped />);
    press(screen.getByRole("button", { name: "Outside" }));
    fireEvent.keyDown(window, { key: "/" });
    expect(onSlash).not.toHaveBeenCalled();
    press(screen.getByRole("button", { name: "Inside" }));
    expect(onSlash).toHaveBeenCalledOnce();
  });
});
