import { renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { useTrackerIndex } from "@/lib/work";
import {
  decisionItems,
  graphOf,
  layoutGraph,
  type MapEdge,
  placesOf,
  trendChart,
  wrapTitle,
} from "@/lib/work-visuals";
import {
  makeAreaTrends,
  makeVisualTracker,
  V,
} from "@/test/work-visual-fixtures";

function indexOf() {
  const tracker = makeVisualTracker();
  const { result } = renderHook(() => useTrackerIndex(tracker));
  return { tracker, index: result.current };
}

function edge(edges: MapEdge[], from: string, to: string) {
  return edges.find((e) => e.from === from && e.to === to);
}

describe("the dependency graph", () => {
  it("draws a chain across projects with each link", () => {
    const { index } = indexOf();
    const { edges } = graphOf([...index.items.values()], index);
    expect(edge(edges, V.fence, V.pad)).toEqual({
      from: V.fence,
      to: V.pad,
      kind: "blocker",
      broken: false,
    });
    expect(edge(edges, V.shed, V.pad)?.kind).toBe("parent");
    expect(edge(edges, V.fence, V.quote)?.kind).toBe("parent");
  });

  it("marks a link to a Dropped or a Merged item broken, and no other", () => {
    const { index } = indexOf();
    const { edges } = graphOf([...index.items.values()], index);
    expect(edge(edges, V.oldPaint, V.paint)?.broken).toBe(true);
    expect(edge(edges, V.oldDoor, V.door)?.broken).toBe(true);
    expect(edges.filter((e) => e.broken).map((e) => [e.from, e.to])).toEqual([
      [V.oldPaint, V.paint],
      [V.oldDoor, V.door],
    ]);
  });

  it("lays blockers and parents out before what waits on them", () => {
    const { index } = indexOf();
    const graph = graphOf([...index.items.values()], index);
    const at = (layout: ReturnType<typeof layoutGraph>, id: string) =>
      layout.nodes.find((n) => n.item.id === id) ?? { x: Number.NaN, y: 0 };
    const across = layoutGraph(graph);
    expect(at(across, V.fence).x).toBeLessThan(at(across, V.pad).x);
    expect(at(across, V.shed).x).toBeLessThan(at(across, V.pad).x);
    const down = layoutGraph(graph, "TB");
    expect(at(down, V.fence).y).toBeLessThan(at(down, V.pad).y);
    for (const e of across.edges) expect(e.points.length).toBeGreaterThan(1);
  });

  it("wraps a long title and cuts what does not fit", () => {
    expect(wrapTitle("Pour the pad")).toEqual(["Pour the pad"]);
    const lines = wrapTitle(
      "Ask the neighbours about moving the shared fence line back a little",
    );
    expect(lines).toHaveLength(3);
    expect(lines[2].endsWith("…")).toBe(true);
  });
});

describe("the decision tree", () => {
  it("holds the decision, each option, and each option's work", () => {
    const { index } = indexOf();
    const graph = graphOf(decisionItems(index, V.beds), index);
    expect(graph.items.map((i) => i.id)).toEqual([
      V.beds,
      V.raised,
      V.build,
      V.spiral,
      V.stones,
      V.pond,
      V.dig,
    ]);
    for (const option of [V.raised, V.spiral, V.pond]) {
      expect(edge(graph.edges, V.beds, option)?.kind).toBe("option");
    }
    // Dropped work under a dropped option is expected, not broken.
    expect(edge(graph.edges, V.pond, V.dig)).toMatchObject({
      kind: "parent",
      broken: false,
    });
  });
});

describe("the places grid", () => {
  it("groups each place's open items by state; a place with none is clear", () => {
    const { tracker } = indexOf();
    const cards = placesOf(tracker.places, tracker.items);
    expect(cards.map((c) => c.place.name)).toEqual([
      "Back yard",
      "Potting bench",
      "Garage",
    ]);
    const [yard, bench, garage] = cards;
    expect(yard.groups.map((g) => [g.state, g.items.map((i) => i.id)])).toEqual(
      [
        ["blocked", [V.pad]],
        ["waiting", [V.quote]],
      ],
    );
    expect(bench.partOf).toBe("Back yard");
    expect(garage.groups).toEqual([]);
  });
});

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
