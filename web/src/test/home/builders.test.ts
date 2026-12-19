import { describe, expect, it } from "vitest";
import { listRead } from "./builders";

const house = listRead("tasks");
const rowOf = (title: string, read = house) =>
  read.rows.find((r) => r.cells?.title?.text === title);

describe("the fixture's Tasks read, true to the server", () => {
  it("sends each row's toggle as the server does: Done when open, Reopen when done, none otherwise", () => {
    const open = rowOf("Clear the gutters before the crew arrives");
    expect(open?.toggle).toMatchObject({
      key: "done",
      label: "Done",
      defaults: { status: "done" },
      expect_status: "open",
    });
    expect(open?.can_complete).toBe(true);
    expect(rowOf("Get three roof quotes")?.toggle).toMatchObject({
      key: "reopen",
      label: "Reopen",
    });
    for (const title of [
      "Insulate the attic while the roof is open",
      "Replace the range hood filter",
    ]) {
      expect(rowOf(title)?.toggle).toBeNull();
      expect(rowOf(title)?.can_complete).toBe(false);
    }
    expect(listRead("decisions").rows.every((r) => !r.toggle)).toBe(true);
  });

  it("words Waits on with no tone, never repeating the row's Who", () => {
    // The waited-on firm does the task: the ask alone.
    expect(rowOf("Book a start date")?.cells?.waits).toEqual({
      text: "Asked Dec 2",
    });
    // Another party: its name, then the ask.
    expect(rowOf("Set up internet at the new place")?.cells?.waits).toEqual({
      text: "Brightline Internet",
      avatar: { initials: "B", tone: "firm" },
      detail: "asked Dec 12",
    });
    // Behind a step, which the status names: the step alone.
    expect(rowOf("Tear off and replace")?.cells?.waits).toEqual({
      text: "Book a start date",
    });
    expect(house.rows.every((r) => !r.cells?.waits?.tone)).toBe(true);
  });

  it("keys project, phase, who and waits groups by id, with the server's Add rows", () => {
    for (const group of ["project", "phase", "who", "waits"]) {
      const read = listRead("tasks", { group });
      for (const g of read.groups.filter((g) => g.key !== "none")) {
        expect(g.key, `${group}: ${g.label}`).toMatch(/^\d0000000-/);
      }
      expect(
        read.rows.every((r) => read.groups.some((g) => g.key === r.group_key)),
      ).toBe(true);
    }
    const adds = (group: string) => [
      ...new Set(listRead("tasks", { group }).groups.map((g) => g.add_label)),
    ];
    expect(adds("project")).toEqual(["Add task"]);
    expect(adds("who")).toEqual(["Add task", null]);
    expect(adds("none")).toEqual(["Add task"]);
    for (const group of ["phase", "status", "waits"]) {
      expect(adds(group)).toEqual([null]);
    }
  });

  it("marks Owner grouped under the project grouping, as the server hides it", () => {
    const grouped = house.columns.filter((c) => c.grouped).map((c) => c.key);
    expect(grouped).toEqual(["project", "phase", "owner"]);
  });

  it("ranks Project before Who to drop in By date, as the server does", () => {
    const ranks = Object.fromEntries(
      listRead("tasks", { view: "by_date" }).columns.map((c) => [
        c.key,
        c.drop_rank,
      ]),
    );
    expect(ranks).toMatchObject({ project: 4, who: 5 });
  });

  it("words a By date range with an en dash between two whole days", () => {
    const metas = listRead("tasks", { view: "by_date" }).groups.map(
      (g) => g.meta,
    );
    expect(metas).toContain("Dec 17 – Dec 20");
    expect(metas.filter(Boolean).every((m) => m?.includes(" \u2013 "))).toBe(
      true,
    );
  });

  it("says Sorted by only for a sort that is not the view's, and nothing for a grouping", () => {
    expect(listRead("tasks", { sort: "due" }).sorted_words).toBe(
      "Sorted by Due",
    );
    expect(listRead("tasks", { group: "status" }).sorted_words).toBeNull();
  });

  it("sorts every row by the sort, then by group, those with no value last", () => {
    const read = listRead("tasks", { sort: "who", group: "none" });
    const who = read.rows.map((r) => r.cells?.who?.text);
    const named = who
      .filter((w) => w !== "Nobody yet")
      .map((w) => w?.toLowerCase());
    expect(named).toEqual([...named].sort());
    expect(who.slice(-2)).toEqual(["Nobody yet", "Nobody yet"]);
  });
});
