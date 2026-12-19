import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Kbd } from "./Kbd";
import { Tooltip } from "./Tooltip";

describe("Tooltip", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  function renderDetails() {
    render(
      <Tooltip content="Hide the details">
        <button type="button">Details</button>
      </Tooltip>,
    );
    return screen.getByRole("button", { name: "Details" });
  }

  it("describes its control while hidden", () => {
    const button = renderDetails();
    expect(button).toHaveAccessibleDescription("Hide the details");
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  });

  it("shows after 500 ms of hover and hides on leave", () => {
    const button = renderDetails();
    fireEvent.pointerEnter(button);
    act(() => vi.advanceTimersByTime(499));
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
    act(() => vi.advanceTimersByTime(1));
    expect(screen.getByRole("tooltip")).toHaveTextContent("Hide the details");
    fireEvent.pointerLeave(button);
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  });

  it("does not show when the pointer leaves before the delay", () => {
    const button = renderDetails();
    fireEvent.pointerEnter(button);
    fireEvent.pointerLeave(button);
    act(() => vi.advanceTimersByTime(1000));
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  });

  it("shows at once on keyboard focus and hides on blur", () => {
    const button = renderDetails();
    act(() => button.focus());
    expect(screen.getByRole("tooltip")).toBeInTheDocument();
    act(() => button.blur());
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  });

  it("hides on Escape and keeps that key from anything else", () => {
    const onOuterKey = vi.fn();
    render(
      // biome-ignore lint/a11y/noStaticElementInteractions: listens for a key that must not arrive.
      <div onKeyDown={onOuterKey}>
        <Tooltip content="Hide the details">
          <button type="button">Details</button>
        </Tooltip>
      </div>,
    );
    const button = screen.getByRole("button", { name: "Details" });
    act(() => button.focus());
    fireEvent.keyDown(button, { key: "Escape" });
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
    expect(button).toHaveFocus();
    expect(onOuterKey).not.toHaveBeenCalled();
    fireEvent.keyDown(button, { key: "Escape" });
    expect(onOuterKey).toHaveBeenCalledOnce();
  });

  it("shows one tooltip at a time", () => {
    render(
      <>
        <Tooltip content="Rename the view">
          <button type="button">Rename</button>
        </Tooltip>
        <Tooltip content="Delete the view">
          <button type="button">Delete</button>
        </Tooltip>
      </>,
    );
    act(() => screen.getByRole("button", { name: "Rename" }).focus());
    fireEvent.pointerEnter(screen.getByRole("button", { name: "Delete" }));
    act(() => vi.advanceTimersByTime(500));
    expect(screen.getAllByRole("tooltip")).toHaveLength(1);
    expect(screen.getByRole("tooltip")).toHaveTextContent("Delete the view");
  });

  it("names an icon-only control with `names`", () => {
    render(
      <Tooltip content="Row height: Compact" names>
        <button type="button">
          <svg aria-hidden />
        </button>
      </Tooltip>,
    );
    expect(
      screen.getByRole("button", { name: "Row height: Compact" }),
    ).toBeInTheDocument();
  });

  it("keeps the child's own handlers and ref", () => {
    const onFocus = vi.fn();
    const ref = { current: null as HTMLButtonElement | null };
    render(
      <Tooltip content="Hide the details">
        <button ref={ref} type="button" onFocus={onFocus}>
          Details
        </button>
      </Tooltip>,
    );
    act(() => ref.current?.focus());
    expect(onFocus).toHaveBeenCalledOnce();
    expect(ref.current).toBe(screen.getByRole("button", { name: "Details" }));
  });

  it("stays shown while `open`, in the shared look, mounted in the body", () => {
    render(
      <Tooltip content="Hide the details" open>
        <button type="button">Details</button>
      </Tooltip>,
    );
    const tip = screen.getByRole("tooltip");
    expect(tip.parentElement).toBe(document.body);
    expect(tip).toHaveClass(
      "z-50",
      "rounded-md",
      "max-w-64",
      "bg-foreground",
      "text-background",
      "px-2",
      "py-1",
      "text-xs",
      "shadow-lg",
      "motion-reduce:transition-none",
    );
  });

  it("hides a hover-shown tooltip on Escape while focus is elsewhere", () => {
    render(
      <>
        <Tooltip content="Hide the details">
          <button type="button">Details</button>
        </Tooltip>
        <button type="button">Elsewhere</button>
      </>,
    );
    fireEvent.pointerEnter(screen.getByRole("button", { name: "Details" }));
    act(() => vi.advanceTimersByTime(500));
    expect(screen.getByRole("tooltip")).toBeInTheDocument();
    const elsewhere = screen.getByRole("button", { name: "Elsewhere" });
    elsewhere.focus();
    fireEvent.keyDown(elsewhere, { key: "Escape" });
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  });

  it("keeps an edge in forced colors and tints a key inside it", () => {
    render(
      <Tooltip open content={<Kbd>/</Kbd>}>
        <button type="button">Search</button>
      </Tooltip>,
    );
    expect(screen.getByRole("tooltip")).toHaveClass(
      "border",
      "border-transparent",
    );
    expect(screen.getByText("/")).toHaveClass(
      "bg-background/15",
      "text-background",
    );
  });
});
