import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { useStableOrder } from "./useStableOrder";

function render(rows: string[], resetKey = "view") {
  return renderHook(
    ({ rows, resetKey }) => useStableOrder(rows, { id: (r) => r, resetKey }),
    { initialProps: { rows, resetKey } },
  );
}

describe("useStableOrder", () => {
  it("keeps the shown order when the server reorders, until Sort again", () => {
    const hook = render(["1", "2", "3"]);
    expect(hook.result.current.stale).toBe(false);

    hook.rerender({ rows: ["3", "1", "2"], resetKey: "view" });
    expect(hook.result.current.rows).toEqual(["1", "2", "3"]);
    expect(hook.result.current.stale).toBe(true);

    act(() => hook.result.current.sortAgain());
    expect(hook.result.current.rows).toEqual(["3", "1", "2"]);
    expect(hook.result.current.stale).toBe(false);
  });

  it("puts a new row where the server's order puts it, not behind the fold", () => {
    const hook = render(["1", "2", "3", "4", "5", "6", "7"]);
    hook.rerender({
      rows: ["new", "1", "2", "between", "3", "4", "5", "6", "7"],
      resetKey: "view",
    });
    expect(hook.result.current.rows).toEqual([
      "new",
      "1",
      "2",
      "between",
      "3",
      "4",
      "5",
      "6",
      "7",
    ]);
    expect(hook.result.current.stale).toBe(false);
  });

  it("puts a new row after the row before it in the server's order", () => {
    const hook = render(["1", "2", "3"]);
    hook.rerender({ rows: ["3", "1", "2"], resetKey: "view" });
    hook.rerender({ rows: ["3", "new", "1", "2"], resetKey: "view" });
    expect(hook.result.current.rows).toEqual(["1", "2", "3", "new"]);
  });

  it("gives a row that leaves and comes back its old place", () => {
    const hook = render(["1", "2", "3"]);
    hook.rerender({ rows: ["1", "3"], resetKey: "view" });
    expect(hook.result.current.rows).toEqual(["1", "3"]);
    hook.rerender({ rows: ["1", "3", "2"], resetKey: "view" });
    expect(hook.result.current.rows).toEqual(["1", "2", "3"]);
  });

  it("shows the server's order when the reset key changes", () => {
    const hook = render(["1", "2"]);
    hook.rerender({ rows: ["2", "1"], resetKey: "view" });
    expect(hook.result.current.rows).toEqual(["1", "2"]);
    hook.rerender({ rows: ["2", "1"], resetKey: "another project" });
    expect(hook.result.current.rows).toEqual(["2", "1"]);
    expect(hook.result.current.stale).toBe(false);
  });
});
