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
  it("a placed row keeps its place after the refetch", () => {
    const hook = render(["1", "2", "3"]);
    act(() => hook.result.current.place(["3"], { group: "", beforeId: "1" }));
    expect(hook.result.current.rows).toEqual(["3", "1", "2"]);
    expect(hook.result.current.stale).toBe(true);
    hook.rerender({ rows: ["3", "1", "2"], resetKey: "view" });
    expect(hook.result.current.rows).toEqual(["3", "1", "2"]);
    expect(hook.result.current.stale).toBe(false);
  });

  it("an id placed before it arrives takes that place", () => {
    const hook = render(["1", "2"]);
    act(() => hook.result.current.place(["new"], { group: "", beforeId: "2" }));
    expect(hook.result.current.rows).toEqual(["1", "2"]);
    expect(hook.result.current.stale).toBe(false);
    hook.rerender({ rows: ["1", "new", "2"], resetKey: "view" });
    expect(hook.result.current.rows).toEqual(["1", "new", "2"]);
    expect(hook.result.current.stale).toBe(false);
  });

  it("rows placed together stay together", () => {
    const hook = render(["1", "2", "3", "4"]);
    act(() => hook.result.current.place(["1", "2"], { group: "" }));
    expect(hook.result.current.rows).toEqual(["3", "4", "1", "2"]);
  });

  it("puts new rows after the held rows, in the server's order", () => {
    const hook = render(["1", "2", "3"]);
    hook.rerender({
      rows: ["new", "1", "2", "between", "3"],
      resetKey: "view",
    });
    expect(hook.result.current.rows).toEqual(["1", "2", "3", "new", "between"]);
  });

  it("puts a next page after the held rows when held rows now sort among it", () => {
    const hook = render(["a", "b", "c", "d", "e", "f"]);
    // b and d were changed to sort later; the next page brings them among new rows.
    hook.rerender({
      rows: ["a", "c", "e", "f", "g", "b", "h", "i", "d", "j"],
      resetKey: "view",
    });
    expect(hook.result.current.rows).toEqual([
      "a",
      "b",
      "c",
      "d",
      "e",
      "f",
      "g",
      "h",
      "i",
      "j",
    ]);
  });

  it("drops a row that leaves the server's rows", () => {
    const hook = render(["1", "2", "3"]);
    hook.rerender({ rows: ["1", "3"], resetKey: "view" });
    expect(hook.result.current.rows).toEqual(["1", "3"]);
  });

  it("gives a row that leaves and comes back its old place", () => {
    const hook = render(["1", "2", "3"]);
    hook.rerender({ rows: ["1", "3"], resetKey: "view" });
    expect(hook.result.current.rows).toEqual(["1", "3"]);
    hook.rerender({ rows: ["1", "3", "2"], resetKey: "view" });
    expect(hook.result.current.rows).toEqual(["1", "2", "3"]);
  });

  it("keeps a row in the group it was first shown in, or is placed last in", () => {
    type Row = { id: string; group: string };
    const hook = renderHook(
      ({ rows }) =>
        useStableOrder(rows, { id: (r) => r.id, group: (r) => r.group }),
      {
        initialProps: {
          rows: [
            { id: "1", group: "a" },
            { id: "2", group: "a" },
            { id: "3", group: "b" },
          ] as Row[],
        },
      },
    );
    const moved = { id: "2", group: "b" };
    hook.rerender({
      rows: [{ id: "1", group: "a" }, moved, { id: "3", group: "b" }],
    });
    expect(hook.result.current.groupOf("2")).toBe("a");
    expect(hook.result.current.rows[1]).toBe(moved);
    expect(hook.result.current.stale).toBe(true);

    act(() => hook.result.current.place(["2"], { group: "b" }));
    expect(hook.result.current.rows.map((r) => r.id)).toEqual(["1", "3", "2"]);
    expect(hook.result.current.groupOf("2")).toBe("b");
    // The server has it first in the group.
    expect(hook.result.current.stale).toBe(true);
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
