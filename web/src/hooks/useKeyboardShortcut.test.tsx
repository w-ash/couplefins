import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { useKeyboardShortcut } from "./useKeyboardShortcut";

function Shell({
  onSlash,
  inFields = false,
  enabled = true,
}: {
  onSlash: () => void;
  inFields?: boolean;
  enabled?: boolean;
}) {
  useKeyboardShortcut(["/"], onSlash, { enabled, inFields });
  return (
    <>
      <div>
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

function AltUp({ onUp }: { onUp: () => void }) {
  useKeyboardShortcut(["alt", "ArrowUp"], onUp);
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

  it("does not match a cmd chord with Shift or Alt it does not name", () => {
    const onK = vi.fn();
    render(<CmdK onK={onK} />);
    fireEvent.keyDown(window, { key: "k", metaKey: true, shiftKey: true });
    fireEvent.keyDown(window, { key: "k", ctrlKey: true, altKey: true });
    expect(onK).not.toHaveBeenCalled();
  });

  it("does not match an alt chord while Ctrl or Meta is held", () => {
    const onUp = vi.fn();
    render(<AltUp onUp={onUp} />);
    const key = { key: "ArrowUp", altKey: true };
    fireEvent.keyDown(window, { ...key, ctrlKey: true });
    fireEvent.keyDown(window, { ...key, metaKey: true });
    expect(onUp).not.toHaveBeenCalled();
    fireEvent.keyDown(window, key);
    expect(onUp).toHaveBeenCalledOnce();
  });

  it("does not act while a modal dialog is open, even on a key inside it", () => {
    const onK = vi.fn();
    render(
      <>
        <CmdK onK={onK} />
        <dialog open>
          <button type="button">In the dialog</button>
        </dialog>
      </>,
    );
    fireEvent.keyDown(screen.getByRole("button", { name: "In the dialog" }), {
      key: "k",
      metaKey: true,
    });
    expect(onK).not.toHaveBeenCalled();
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
});
