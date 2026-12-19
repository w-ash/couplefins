/** The area trends chart as pure data: one row per snapshot, with the bands over the budget. */

import type { TrendPointResponse } from "@/api/generated/model";

function money(value: string | null): number | null {
  return value === null ? null : Number(value);
}

/** How far the forecast sits over the budget, in percent; null with no budget. */
export function overPercent(point: TrendPointResponse): number | null {
  const budget = money(point.budget);
  const forecast = money(point.forecast);
  if (budget === null || forecast === null || budget <= 0) return null;
  return ((forecast - budget) / budget) * 100;
}

export interface TrendRow {
  asOf: string;
  budget: number | null;
  committed: number | null;
  forecast: number | null;
  /** 5% to 10% over budget. */
  over: [number, number] | null;
  /** More than 10% over budget, up to the chart's top. */
  wellOver: [number, number] | null;
}

interface TrendChart {
  rows: TrendRow[];
  domain: [number, number];
  /** Round values for the axis, from the domain's bottom to its top. */
  ticks: number[];
}

/** A round step near `raw`: 1, 2, 2.5, or 5 times a power of ten. */
function niceStep(raw: number): number {
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].find((m) => m * power >= raw) ?? 10;
  return step * power;
}

/** One chart row per snapshot date, with the two bands over the budget. */
export function trendChart(points: TrendPointResponse[]): TrendChart {
  const values = points
    .flatMap((p) => [p.budget, p.committed, p.forecast].map(money))
    .filter((v): v is number => v !== null);
  const budgets = points
    .map((p) => money(p.budget))
    .filter((v): v is number => v !== null);
  const top = Math.max(1, ...values, ...budgets.map((b) => b * 1.12));
  const bottom = Math.max(0, Math.min(top, ...values) * 0.9);
  const step = niceStep((top - bottom) / 5);
  const lo = Math.floor(bottom / step) * step;
  const hi = Math.ceil(top / step) * step;
  return {
    domain: [lo, hi],
    ticks: Array.from(
      { length: Math.round((hi - lo) / step) + 1 },
      (_, i) => lo + i * step,
    ),
    rows: points.map((p) => {
      const budget = money(p.budget);
      return {
        asOf: p.as_of,
        budget,
        committed: money(p.committed),
        forecast: money(p.forecast),
        over: budget === null ? null : [budget * 1.05, budget * 1.1],
        wellOver:
          budget === null ? null : [budget * 1.1, Math.max(hi, budget * 1.1)],
      };
    }),
  };
}
