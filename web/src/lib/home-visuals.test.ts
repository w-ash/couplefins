import { describe, expect, it } from "vitest";
import { trendChart } from "@/lib/home-visuals";
import { makeAreaTrends } from "@/test/home-visual-fixtures";

describe("area trends", () => {
  it("has one row per snapshot, and 7% over sits in the 5-10% band", () => {
    const yard = makeAreaTrends()[1];
    const { rows, domain, ticks } = trendChart(yard.points);
    expect(
      rows.map((r) => [r.asOf, r.budget, r.committed, r.forecast]),
    ).toEqual([
      ["2026-11-01", 10000, 1000, 9800],
      ["2026-11-15", 10000, 2500.5, 10300],
      ["2026-12-01", 10000, 4000, 10700],
    ]);
    const [lo, hi] = rows[2].over ?? [0, 0];
    expect(lo).toBeCloseTo(10500);
    expect(hi).toBeCloseTo(11000);
    expect(rows[2].forecast).toBeGreaterThan(lo);
    expect(rows[2].forecast).toBeLessThan(hi);
    expect(domain).toEqual([0, 12500]);
    expect(ticks).toEqual([0, 2500, 5000, 7500, 10000, 12500]);
  });
});
