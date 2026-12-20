import { describe, expect, it } from "vitest";
import { listRead } from "./builders";
import { decisionRecord, projectRecord, taskRecord } from "./record-builders";

const house = listRead("tasks");
const rowOf = (title: string, read = house) =>
  read.rows.find((r) => r.cells?.title?.text === title);

describe("the fixture's Tasks read, true to the server", () => {
  it("sends each row's toggle as the server does: Mark done when open, Reopen when done, none otherwise", () => {
    const open = rowOf("Clear the gutters before the crew arrives");
    expect(open?.toggle).toMatchObject({
      key: "done",
      label: "Mark done",
      defaults: { status: "done" },
      expect_status: "open",
    });
    expect(rowOf("Get three roof quotes")?.toggle).toMatchObject({
      key: "reopen",
      label: "Reopen",
    });
    for (const title of [
      "Insulate the attic while the roof is open",
      "Replace the range hood filter",
    ]) {
      expect(rowOf(title)?.toggle).toBeNull();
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
      ...new Set(
        listRead("tasks", { group }).groups.map((g) =>
          g.adds.map((a) => a.label.replace(g.label, "…")).join(),
        ),
      ),
    ];
    expect(adds("project")).toEqual(["Add task"]);
    expect(adds("who")).toEqual(["Add task for …", ""]);
    expect(adds("none")).toEqual(["Add task"]);
    for (const group of ["phase", "status", "waits"]) {
      expect(adds(group)).toEqual([""]);
    }
  });

  it("adds nothing where the new row would not show", () => {
    for (const options of [
      { view: "soon" },
      { view: "done" },
      { q: "roof" },
      { filters: { who: ["none"] } },
    ]) {
      const read = listRead("tasks", options);
      expect(read.groups.flatMap((g) => g.adds)).toEqual([]);
      expect(read.empty.adds).toEqual([]);
    }
  });

  it("hides Phase under the project grouping and not Owner, whose name can differ down a group, as the server does", () => {
    const grouped = house.columns.filter((c) => c.grouped).map((c) => c.key);
    expect(grouped).toEqual(["project", "phase"]);
  });

  it("ends the columns Firm due, Changed, Owner, as the server does", () => {
    expect(house.columns.slice(-3).map((c) => c.key)).toEqual([
      "firm_due",
      "changed",
      "owner",
    ]);
  });

  it("gives a date its year only more than six months from today, as the server does", () => {
    const due = (title: string) => rowOf(title)?.cells?.due?.text;
    expect(due("Clear the gutters before the crew arrives")).toBe("Dec 19");
    expect(house.rows.map((r) => r.cells?.due?.text)).toContain("Jan 6");
    const meta = (label: string) =>
      listRead("projects").groups.find((g) => g.label === label)?.meta;
    expect(meta("Move-in")).toBe("Dec 1 – Jan 15");
    expect(meta("Year 1")).toBe("Apr 1 – Dec 31, 2027");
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

  it("says what it sorts or groups by when that is not the view's, and then drags no row, as the server does", () => {
    const drags = (read: typeof house) => read.rows.some((r) => r.can_drag);
    expect(house.sorted_words).toBeNull();
    expect(drags(house)).toBe(true);
    for (const [options, words] of [
      [{ sort: "due" }, "Sorted by Due"],
      [{ group: "status" }, "Grouped by Status"],
      [{ group: "none" }, "Not grouped"],
    ] as const) {
      const read = listRead("tasks", options);
      expect(read.sorted_words).toBe(words);
      expect(read.reorders).toBe(true);
      expect(drags(read)).toBe(false);
    }
    // By date has no order of its own.
    const dated = listRead("tasks", { view: "by_date" });
    expect([dated.reorders, dated.sorted_words]).toEqual([false, null]);
  });

  it("nests every priority under its phase, and a settled step has no order group", () => {
    const { groups, rows } = listRead("projects");
    const top = groups.filter((g) => !g.parent_key);
    for (const phase of top) {
      const under = groups.filter((g) => g.parent_key === phase.key);
      expect(under.map((g) => g.label)).toEqual([
        "Must",
        "Should",
        "Could",
        "Won't",
        "No priority",
      ]);
      expect(under.reduce((n, g) => n + g.count, 0)).toBe(phase.count);
      expect(phase.reorder_group).toBeNull();
    }
    for (const row of rows) {
      expect(
        groups.find((g) => g.key === row.group_key)?.reorder_group,
      ).toEqual(row.reorder_group);
    }
    expect(rowOf("Get three roof quotes")?.reorder_group).toBeNull();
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

describe("one fixture house", () => {
  it("a row of the house and its record share an id and a title", () => {
    for (const [kind, record] of [
      ["tasks", taskRecord()],
      ["projects", projectRecord()],
      ["decisions", decisionRecord()],
    ] as const) {
      const row = listRead(kind).rows.find((r) => r.id === record.id);
      expect(row?.cells?.title?.text, kind).toBe(record.title);
      expect(row?.link).toEqual({ kind: record.type, id: record.id });
    }
  });
});
