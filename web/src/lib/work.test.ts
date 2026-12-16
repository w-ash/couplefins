import { describe, expect, it } from "vitest";
import { itemPath, settableStatuses } from "./work";

describe("itemPath", () => {
  it("opens projects and decisions on their pages, other work at its row on its project's", () => {
    expect(itemPath({ id: "a", type: "project" })).toBe("/work/projects/a");
    expect(itemPath({ id: "b", type: "decision" })).toBe("/work/decisions/b");
    expect(itemPath({ id: "c", type: "task", project_id: "a" })).toBe(
      "/work/projects/a#item-c",
    );
    expect(itemPath({ id: "d", type: "task" })).toBeNull();
  });
});

describe("settableStatuses", () => {
  it("starts a new item Proposed, open, or on hold", () => {
    expect(settableStatuses("task", true)).toEqual([
      "proposed",
      "open",
      "on_hold",
    ]);
  });

  it("never offers done on a decision or an option", () => {
    expect(settableStatuses("decision", false)).toEqual([
      "proposed",
      "open",
      "on_hold",
      "dropped",
    ]);
    expect(settableStatuses("option", false)).not.toContain("done");
    expect(settableStatuses("task", false)).toContain("done");
  });
});
