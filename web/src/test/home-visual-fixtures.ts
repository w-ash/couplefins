import type { AreaTrendResponse } from "@/api/generated/model";

/** Two areas: the yard drifting to 7% over budget, the kitchen under it. */
export function makeAreaTrends(): AreaTrendResponse[] {
  return [
    {
      area_key: "kitchen",
      name: "Kitchen",
      points: [
        {
          as_of: "2026-12-01",
          budget: "50000.00",
          committed: "0.00",
          forecast: "48000.00",
          band: "within",
        },
      ],
    },
    {
      area_key: "yard",
      name: "Yard",
      points: [
        {
          as_of: "2026-11-01",
          budget: "10000.00",
          committed: "1000.00",
          forecast: "9800.00",
          band: "within",
        },
        {
          as_of: "2026-11-15",
          budget: "10000.00",
          committed: "2500.50",
          forecast: "10300.00",
          band: "watch",
        },
        {
          as_of: "2026-12-01",
          budget: "10000.00",
          committed: "4000.00",
          forecast: "10700.00",
          band: "over",
        },
      ],
    },
  ];
}
