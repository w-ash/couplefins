import { describe, expect, it } from "vitest";
import { settableStatuses } from "./home";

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
