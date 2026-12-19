import { fireEvent, render, screen } from "@testing-library/react";
import { useRef } from "react";
import { describe, expect, it } from "vitest";
import { useRovingFocus } from "./useRovingFocus";

const NAMES = ["Garden", "Gate", "Roof", "Kitchen"];

function List({
  wrap,
  typeahead,
  disabled = [],
}: {
  wrap?: boolean;
  typeahead?: boolean;
  disabled?: string[];
}) {
  const ref = useRef<HTMLDivElement>(null);
  const onKeyDown = useRovingFocus(ref, "button", { wrap, typeahead });
  return (
    // biome-ignore lint/a11y/noStaticElementInteractions: a test list.
    <div ref={ref} onKeyDown={onKeyDown}>
      {NAMES.map((name) => (
        <button key={name} type="button" disabled={disabled.includes(name)}>
          {name}
        </button>
      ))}
    </div>
  );
}

const button = (name: string) => screen.getByRole("button", { name });
const stops = () =>
  screen.getAllByRole("button").filter((b) => b.tabIndex === 0);

function key(name: string) {
  fireEvent.keyDown(document.activeElement as HTMLElement, { key: name });
}

describe("useRovingFocus", () => {
  it("holds one Tab stop, the first item at first", () => {
    render(<List />);
    expect(stops()).toEqual([button("Garden")]);
  });

  it("moves with the arrows, wrapping, and the Tab stop follows focus", () => {
    render(<List />);
    button("Garden").focus();
    key("ArrowDown");
    expect(button("Gate")).toHaveFocus();
    expect(stops()).toEqual([button("Gate")]);
    key("ArrowUp");
    key("ArrowUp");
    expect(button("Kitchen")).toHaveFocus();
    key("ArrowDown");
    expect(button("Garden")).toHaveFocus();
  });

  it("stops at the ends without wrap", () => {
    render(<List wrap={false} />);
    button("Garden").focus();
    key("ArrowUp");
    expect(button("Garden")).toHaveFocus();
    key("End");
    key("ArrowDown");
    expect(button("Kitchen")).toHaveFocus();
  });

  it("goes to the ends with Home and End", () => {
    render(<List />);
    button("Gate").focus();
    key("End");
    expect(button("Kitchen")).toHaveFocus();
    key("Home");
    expect(button("Garden")).toHaveFocus();
  });

  it("jumps by letter with typeahead, to the next match after focus", () => {
    render(<List typeahead />);
    button("Garden").focus();
    key("g");
    expect(button("Gate")).toHaveFocus();
    key("k");
    expect(button("Kitchen")).toHaveFocus();
    fireEvent.keyDown(button("Kitchen"), { key: "r", metaKey: true });
    expect(button("Kitchen")).toHaveFocus();
  });

  it("ignores letters without typeahead", () => {
    render(<List />);
    button("Garden").focus();
    key("r");
    expect(button("Garden")).toHaveFocus();
  });

  it("skips disabled items", () => {
    render(<List disabled={["Gate"]} />);
    button("Garden").focus();
    key("ArrowDown");
    expect(button("Roof")).toHaveFocus();
  });

  it("makes a clicked item the Tab stop", () => {
    render(<List />);
    button("Roof").focus();
    expect(stops()).toEqual([button("Roof")]);
  });
});
