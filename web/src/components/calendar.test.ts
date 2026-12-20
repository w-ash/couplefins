import { describe, expect, it } from "vitest";
import { parseDay } from "./calendar";

const TODAY = "2026-12-17";

describe("parseDay", () => {
  it.each([
    ["2026-12-19", "2026-12-19"],
    [" Dec 22 ", "2026-12-22"],
    ["december 22", "2026-12-22"],
    ["Dec. 22", "2026-12-22"],
    ["12/22", "2026-12-22"],
    ["Dec 17", "2026-12-17"],
    ["Dec 9", "2027-12-09"],
    ["1/5", "2027-01-05"],
    ["Feb 29", "2028-02-29"],
    ["Dec 9, 2026", "2026-12-09"],
    ["Dec 9 2026", "2026-12-09"],
    ["12/9/2026", "2026-12-09"],
    ["12/9/26", "2026-12-09"],
  ])("reads %s as %s", (typed, day) => {
    expect(parseDay(typed, false, TODAY)).toBe(day);
  });

  it.each([
    ["Dec 9", "2026-12-09"],
    ["12/17", "2026-12-17"],
    ["Dec 22", "2025-12-22"],
    ["1/5", "2026-01-05"],
    ["Feb 29", "2024-02-29"],
    ["Dec 22, 2026", "2026-12-22"],
  ])("reads %s as %s for a day that has passed", (typed, day) => {
    expect(parseDay(typed, true, TODAY)).toBe(day);
  });

  it.each([
    "",
    "soon",
    "Dec",
    "De 22",
    "Foo 12",
    "13/1",
    "Feb 30",
    "2/30/2027",
    "2026-12-",
    "2026-13-01",
    "12/22/202",
  ])("takes %s for no day", (typed) => {
    expect(parseDay(typed, false, TODAY)).toBeNull();
  });
});
