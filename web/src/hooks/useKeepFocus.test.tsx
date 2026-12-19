import { act, render, screen } from "@testing-library/react";
import { type ReactNode, useRef } from "react";
import { describe, expect, it } from "vitest";
import { useKeepFocusIn } from "./useKeepFocus";

const ROW_TITLE = "li > a";

/** A list of rows, each a title and a Done button; `inner` puts the list in a keeper of its own. */
function List({ rows, inner = false }: { rows: string[]; inner?: boolean }) {
  const box = useRef<HTMLDivElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  useKeepFocusIn(box, heading, ROW_TITLE);
  const list = (
    <ul>
      {rows.map((row) => (
        <li key={row}>
          <a href={`#${row}`}>{row}</a>
          <button type="button">Done: {row}</button>
        </li>
      ))}
    </ul>
  );
  return (
    <>
      <h1 ref={heading} tabIndex={-1}>
        Tasks
      </h1>
      <div ref={box}>{inner ? <Inner>{list}</Inner> : list}</div>
    </>
  );
}

/** A box with a keeper of its own, whose fallback is its own heading. */
function Inner({ children }: { children: ReactNode }) {
  const box = useRef<HTMLDivElement>(null);
  const title = useRef<HTMLHeadingElement>(null);
  useKeepFocusIn(box, title);
  return (
    <div ref={box}>
      <h2 ref={title} tabIndex={-1}>
        Record
      </h2>
      {children}
    </div>
  );
}

/** Focuses `row`'s Done, then takes the row away. */
async function done(row: string, rows: string[], inner = false) {
  const view = render(<List rows={rows} inner={inner} />);
  screen.getByRole("button", { name: `Done: ${row}` }).focus();
  view.rerender(<List rows={rows.filter((r) => r !== row)} inner={inner} />);
  await act(async () => {});
  return document.activeElement;
}

describe("useKeepFocusIn", () => {
  it("moves focus from a row taken away to the next row's title", async () => {
    expect(await done("b", ["a", "b", "c"])).toBe(
      screen.getByRole("link", { name: "c" }),
    );
  });

  it("moves focus to the previous row's title when the last row is taken away", async () => {
    expect(await done("c", ["a", "b", "c"])).toBe(
      screen.getByRole("link", { name: "b" }),
    );
  });

  it("moves focus to the heading when no row is left", async () => {
    expect(await done("a", ["a"])).toBe(
      screen.getByRole("heading", { name: "Tasks" }),
    );
  });

  it("leaves focus inside a box with a keeper of its own to that keeper", async () => {
    expect(await done("b", ["a", "b", "c"], true)).toBe(
      screen.getByRole("heading", { name: "Record" }),
    );
  });
});
