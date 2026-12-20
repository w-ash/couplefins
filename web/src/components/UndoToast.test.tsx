import { act, fireEvent, render, screen } from "@testing-library/react";
import { useEffect } from "react";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/client";
import { type Undo, UndoToastProvider, useUndoToast } from "./UndoToast";

/** An editor on a Home page, which says as it goes what it did not save. */
function Editor() {
  const toast = useUndoToast();
  useEffect(() => () => toast("Due not saved"), [toast]);
  return null;
}

/** A cell that can show a toast, and tells each time it is drawn. */
function Cell({ onDraw }: { onDraw: () => void }) {
  useUndoToast();
  onDraw();
  return null;
}

/** A section with a button that shows a toast, a field, and a way off Home. */
function Trigger({
  message,
  undo,
  subject,
}: {
  message: string;
  undo?: Undo;
  subject?: string;
}) {
  const toast = useUndoToast();
  const navigate = useNavigate();
  return (
    <main>
      <h1>Home</h1>
      <section>
        <h2>Next</h2>
        <button type="button" onClick={() => toast(message, undo, subject)}>
          Act
        </button>
      </section>
      <input aria-label="Notes" />
      <button type="button" onClick={() => navigate("/money")}>
        Leave
      </button>
    </main>
  );
}

function setup(message = "Pour the pad: done", undo?: Undo) {
  render(
    <MemoryRouter initialEntries={["/home"]}>
      <UndoToastProvider>
        <Trigger message={message} undo={undo} subject="Pour the pad" />
      </UndoToastProvider>
    </MemoryRouter>,
  );
  const trigger = screen.getByRole("button", { name: "Act" });
  trigger.focus();
  fireEvent.click(trigger);
  return { status: screen.getByRole("status"), trigger };
}

const ctrlZ = (target: Element | Window = window) =>
  fireEvent.keyDown(target, { key: "z", ctrlKey: true });
const undoButton = () => screen.getByRole("button", { name: "Undo" });
const closeButton = () => screen.getByRole("button", { name: "Close" });

afterEach(() => vi.useRealTimers());

describe("UndoToast", () => {
  it("announces only the message and takes no focus", () => {
    const { status, trigger } = setup(undefined, async () => ({
      undone: true,
      words: "Undone",
    }));
    expect(status).toHaveTextContent(/^Pour the pad: done$/);
    expect(status).not.toContainElement(undoButton());
    expect(trigger).toHaveFocus();
  });

  it("draws on the inverted surface, with Close named for the toast", () => {
    setup(undefined, async () => ({ undone: true, words: "Undone" }));
    const surface = undoButton().parentElement as Element;
    expect(surface).toHaveClass("bg-foreground", "text-background");
    expect(surface).not.toHaveClass("bg-card");
    expect(closeButton()).toBeVisible();
  });

  it("replaces the message with Undo's words, and focus on Undo moves to Close", async () => {
    const undo = vi.fn(async () => ({
      undone: true,
      words: "Pour the pad: undone",
    }));
    setup(undefined, undo);
    act(() => undoButton().focus());
    fireEvent.click(undoButton());
    expect(await screen.findByText("Pour the pad: undone")).toBeVisible();
    expect(undo).toHaveBeenCalledOnce();
    expect(screen.queryByRole("button", { name: "Undo" })).toBeNull();
    expect(closeButton()).toHaveFocus();
  });

  it("does nothing on Ctrl+Z while a dialog is open", () => {
    const undo = vi.fn(async () => ({ undone: true, words: "Undone." }));
    setup(undefined, undo);
    const dialog = document.createElement("dialog");
    dialog.setAttribute("open", "");
    document.body.append(dialog);
    ctrlZ();
    expect(undo).not.toHaveBeenCalled();
    dialog.remove();
  });

  it("runs Undo on Ctrl+Z, but not from a field or with Shift", async () => {
    const undo = vi.fn(async () => ({ undone: true, words: "Undone." }));
    setup(undefined, undo);
    ctrlZ(screen.getByRole("textbox", { name: "Notes" }));
    fireEvent.keyDown(window, { key: "z", ctrlKey: true, shiftKey: true });
    expect(undo).not.toHaveBeenCalled();
    ctrlZ();
    expect(await screen.findByText("Undone.")).toBeVisible();
    expect(undo).toHaveBeenCalledOnce();
    // With no Undo showing, the keys do nothing.
    ctrlZ();
    expect(undo).toHaveBeenCalledOnce();
  });

  it("replaces the toast showing", () => {
    render(
      <MemoryRouter initialEntries={["/home"]}>
        <UndoToastProvider>
          <Trigger message="First." />
          <Trigger message="Second." />
        </UndoToastProvider>
      </MemoryRouter>,
    );
    const [first, second] = screen.getAllByRole("button", { name: "Act" });
    fireEvent.click(first);
    fireEvent.click(second);
    expect(screen.getByRole("status")).toHaveTextContent(/^Second\.$/);
  });

  it("stays while focus or the pointer is on it, then 20 seconds", () => {
    vi.useFakeTimers();
    const { status } = setup(undefined, async () => ({
      undone: true,
      words: "Undone.",
    }));
    // Focus on Undo holds the toast.
    act(() => undoButton().focus());
    act(() => vi.advanceTimersByTime(60_000));
    expect(status).toHaveTextContent("Pour the pad: done");
    act(() => screen.getByRole("textbox", { name: "Notes" }).focus());
    const toast = undoButton().parentElement as Element;
    fireEvent.mouseEnter(toast);
    act(() => vi.advanceTimersByTime(60_000));
    expect(status).toHaveTextContent("Pour the pad: done");
    fireEvent.mouseLeave(toast);
    act(() => vi.advanceTimersByTime(19_000));
    expect(status).toHaveTextContent("Pour the pad: done");
    act(() => vi.advanceTimersByTime(1_000));
    expect(status).toBeEmptyDOMElement();
  });

  it("offers Try again with the server's words, for 20 seconds", async () => {
    const undo = vi.fn(async () => {
      throw new ApiError(409, "CONFLICT", "It changed since.");
    });
    const { status } = setup(undefined, undo);
    fireEvent.click(undoButton());
    expect(
      await screen.findByRole("button", { name: "Try again" }),
    ).toBeEnabled();
    expect(status).toHaveTextContent(/^Pour the pad: It changed since\.$/);
    vi.useFakeTimers();
    act(() => screen.getByRole("button", { name: "Try again" }).focus());
    act(() => screen.getByRole("textbox", { name: "Notes" }).focus());
    act(() => vi.advanceTimersByTime(20_000));
    expect(status).toBeEmptyDOMElement();
    ctrlZ();
    expect(undo).toHaveBeenCalledOnce();
  });

  it("closes on leaving Home, and Ctrl+Z does nothing there", () => {
    const undo = vi.fn(async () => ({ undone: true, words: "Undone." }));
    const { status } = setup(undefined, undo);
    fireEvent.click(screen.getByRole("button", { name: "Leave" }));
    expect(status).toBeEmptyDOMElement();
    ctrlZ();
    expect(undo).not.toHaveBeenCalled();
  });

  it("leaving Home closes the toast before an editor there says what it did not save", () => {
    render(
      <MemoryRouter initialEntries={["/home"]}>
        <UndoToastProvider>
          <Routes>
            <Route path="/home" element={<Trigger message="Done" />} />
            <Route path="/money" element={<h1>Money</h1>} />
          </Routes>
          <Routes>
            <Route path="/home" element={<Editor />} />
            <Route path="/money" element={null} />
          </Routes>
        </UndoToastProvider>
      </MemoryRouter>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Act" }));
    fireEvent.click(screen.getByRole("button", { name: "Leave" }));
    expect(screen.getByRole("status")).toHaveTextContent("Due not saved");
  });

  it("a toast draws nothing again that only shows toasts", () => {
    const drawn = vi.fn();
    const cell = <Cell onDraw={drawn} />;
    render(
      <MemoryRouter initialEntries={["/home"]}>
        <UndoToastProvider>
          <Trigger message="Done" />
          {cell}
        </UndoToastProvider>
      </MemoryRouter>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Act" }));
    fireEvent.click(closeButton());
    expect(drawn).toHaveBeenCalledOnce();
  });

  it("says not undone when Undo fails with no words of the server's", async () => {
    const { status } = setup(undefined, async () => {
      throw new ApiError(500, "SERVER", "Boom.");
    });
    fireEvent.click(undoButton());
    expect(
      await screen.findByRole("button", { name: "Try again" }),
    ).toBeVisible();
    expect(status).toHaveTextContent(/^Pour the pad: not undone$/);
  });

  it("returns focus to where it was on Close, else to the section's heading", () => {
    const { trigger } = setup(undefined, async () => ({
      undone: true,
      words: "Undone.",
    }));
    fireEvent.focus(undoButton(), { relatedTarget: trigger });
    act(() => closeButton().focus());
    fireEvent.click(closeButton());
    expect(trigger).toHaveFocus();

    fireEvent.click(trigger);
    trigger.remove();
    act(() => undoButton().focus());
    fireEvent.keyDown(undoButton(), { key: "Escape" });
    expect(screen.getByRole("heading", { name: "Next" })).toHaveFocus();
  });
});
