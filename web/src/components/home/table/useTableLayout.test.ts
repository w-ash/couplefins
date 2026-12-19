import { describe, expect, it } from "vitest";
import type { ColumnOut } from "@/api/generated/model";
import { listRead } from "@/test/home/builders";
import { layoutColumns, type TableChoices } from "./useTableLayout";

const NONE: TableChoices = { hidden: {}, widths: {} };

function layoutAt(
  avail: number,
  {
    view = "open",
    choices = NONE,
    dropped = [],
  }: {
    view?: "open" | "by_date";
    choices?: TableChoices;
    dropped?: string[];
  } = {},
) {
  const read = listRead("tasks", { view });
  const layout = layoutColumns(read.columns, { avail, choices, dropped });
  return { ...layout, keys: layout.shown.map((c) => c.key) };
}

describe("layoutColumns", () => {
  it("at 1608 shows the hidden columns that fit past the title's cap, in the read's order", () => {
    const { keys, widths } = layoutAt(1608);
    // 1608 - 792 = 816; Owner is the project's, so grouped: Firm due leaves 724 and Changed 620.
    expect(keys).toEqual([
      "check",
      "title",
      "status",
      "who",
      "due",
      "waits",
      "place",
      "firm_due",
      "changed",
    ]);
    expect(widths).toEqual({
      check: 36,
      title: 620,
      status: 104,
      who: 176,
      due: 120,
      waits: 240,
      place: 116,
      firm_due: 92,
      changed: 104,
    });
  });

  it("gives every width from the one fit, a person's width among them", () => {
    const choices = { hidden: {}, widths: { waits: 280 } };
    const { widths } = layoutAt(1128, { choices });
    expect(widths.waits).toBe(280);
    expect(widths.title).toBe(296);
    expect(Object.values(widths).reduce((a, b) => a + b, 0)).toBe(1128);
  });

  it("at 1128 shows the six columns and gives the title the rest", () => {
    const { keys, widths, dropped } = layoutAt(1128);
    expect(keys).toEqual([
      "check",
      "title",
      "status",
      "who",
      "due",
      "waits",
      "place",
    ]);
    expect(widths.title).toBe(336);
    expect(dropped).toEqual([]);
  });

  it("at 812 drops by rank until the title has its least width", () => {
    const { keys, widths, dropped } = layoutAt(812);
    expect(keys).toEqual(["check", "title", "status", "who", "due"]);
    expect(dropped).toEqual(["waits", "place"]);
    expect(widths.title).toBe(376);
  });

  it("keeps a column the person hid hidden, and one they showed shown, at any width", () => {
    const choices = { hidden: { owner: true, project: false }, widths: {} };
    const { keys } = layoutAt(1608, { choices });
    expect(keys).toContain("project");
    expect(keys).not.toContain("owner");
  });

  it("drops the rightmost of equal ranks first, and never a column with no rank", () => {
    const col = (
      key: string,
      kind: ColumnOut["kind"],
      drop: number | null,
    ): ColumnOut => ({
      key,
      label: key,
      kind,
      width: kind === "title" ? null : 100,
      min_width: kind === "title" ? 100 : 80,
      align: "start",
      hidden: false,
      sortable: false,
      drop_rank: drop,
      grouped: false,
    });
    const cols = [
      col("title", "title", null),
      col("a", "text", 1),
      col("b", "text", 1),
      col("c", "text", null),
    ];
    expect(
      layoutColumns(cols, { avail: 350, choices: NONE, dropped: [] }).dropped,
    ).toEqual(["b"]);
    expect(
      layoutColumns(cols, { avail: 10, choices: NONE, dropped: [] }).dropped,
    ).toEqual(["a", "b"]);
  });

  it("returns a dropped column only with 16 px to spare", () => {
    // With Place back the fixed columns are 792: it returns from 792 + 240 + 16 = 1048.
    expect(layoutAt(1040, { dropped: ["place"] }).dropped).toEqual(["place"]);
    expect(layoutAt(1048, { dropped: ["place"] }).dropped).toEqual([]);
  });

  it("drops Phase, then Place, in By date, where Project shows", () => {
    expect(layoutAt(1128, { view: "by_date" }).dropped).toEqual([
      "place",
      "phase",
    ]);
  });

  it("drops Project before Who in By date, as the server ranks them", () => {
    const { keys, widths } = layoutAt(812, { view: "by_date" });
    expect(keys).toEqual(["check", "title", "status", "who", "due"]);
    expect(widths.title).toBe(376);
  });
});
