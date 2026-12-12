import { renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { WorkItemResponse } from "@/api/generated/model";
import { useTrackerIndex } from "@/lib/work";
import {
  decisionItems,
  graphOf,
  layoutGraph,
  linksInWords,
  type MapEdge,
  mapItems,
  placesOf,
  timelineOf,
  trendChart,
  wrapTitle,
} from "@/lib/work-visuals";
import { makeItem } from "@/test/work-fixtures";
import {
  makeAreaTrends,
  makeVisualTracker,
  TODAY,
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

describe("the dependency map", () => {
  it("draws a chain across projects with each link", () => {
    const { index } = indexOf();
    const { edges } = graphOf(mapItems(index), index);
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
    const { edges } = graphOf(mapItems(index), index);
    expect(edge(edges, V.oldPaint, V.paint)?.broken).toBe(true);
    expect(edge(edges, V.oldDoor, V.door)?.broken).toBe(true);
    expect(edges.filter((e) => e.broken).map((e) => [e.from, e.to])).toEqual([
      [V.oldPaint, V.paint],
      [V.oldDoor, V.door],
    ]);
  });

  it("for one project, adds what its work waits on", () => {
    const { index } = indexOf();
    const ids = mapItems(index, V.fence).map((i) => i.id);
    // The fence's own work, and the shed task its finish holds up.
    expect(ids).toEqual(
      expect.arrayContaining([V.fence, V.quote, V.pad, V.shed]),
    );
    expect(ids).not.toContain(V.paint);
  });

  it("in words, lists all open work with what waits on what, blockers first", () => {
    const { index } = indexOf();
    const rows = linksInWords(graphOf(mapItems(index), index), index, null);
    const ids = rows.map((r) => r.item.id);
    expect(ids).not.toContain(V.oldPaint);
    expect(ids.indexOf(V.fence)).toBeLessThan(ids.indexOf(V.pad));
    const fence = rows.find((r) => r.item.id === V.fence);
    expect(fence?.holdsUp.map((l) => l.item.id)).toEqual([V.pad]);
    const paint = rows.find((r) => r.item.id === V.paint);
    expect(paint?.after).toEqual([
      { item: expect.objectContaining({ id: V.oldPaint }), broken: true },
    ]);
  });

  it("lays blockers and parents out before what waits on them", () => {
    const { index } = indexOf();
    const graph = graphOf(mapItems(index), index);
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

/**
 * Settled history as the import leaves it: two open projects with open tasks, and a
 * done project holding 21 decided decisions, each with a chosen and a dropped option.
 */
function settledHistory() {
  const items: WorkItemResponse[] = [];
  for (const name of ["fence", "shed"]) {
    items.push(
      makeItem({ id: name, type: "project", title: name, parent_id: null }),
      makeItem({
        id: `${name}-task`,
        title: `Work on the ${name}`,
        parent_id: name,
      }),
    );
  }
  items.push(
    makeItem({
      id: "old",
      type: "project",
      title: "Old kitchen",
      parent_id: null,
      status: "done",
      state: "done",
      resolved: true,
    }),
  );
  for (let n = 0; n < 21; n += 1) {
    items.push(
      makeItem({
        id: `choice-${n}`,
        type: "decision",
        title: `Choice ${n}`,
        parent_id: "old",
        status: "decided",
        state: "decided",
        resolved: true,
      }),
      makeItem({
        id: `oak-${n}`,
        type: "option",
        title: "Oak",
        parent_id: `choice-${n}`,
        status: "decided",
        state: "decided",
        resolved: true,
      }),
      makeItem({
        id: `pine-${n}`,
        type: "option",
        title: "Pine",
        parent_id: `choice-${n}`,
        status: "dropped",
        state: "dropped",
        resolved: true,
      }),
    );
  }
  const { result } = renderHook(() =>
    useTrackerIndex({
      as_of: TODAY,
      items,
      links: [],
      parties: [],
      places: [],
    }),
  );
  return result.current;
}

describe("the map of settled history", () => {
  it("holds only the open work, with no decided decision or chosen option", () => {
    const index = settledHistory();
    expect(mapItems(index).map((i) => i.id)).toEqual([
      "fence",
      "fence-task",
      "shed",
      "shed-task",
    ]);
  });

  it("for the done project, holds the project alone", () => {
    const index = settledHistory();
    expect(mapItems(index, "old").map((i) => i.id)).toEqual(["old"]);
    expect(
      linksInWords(graphOf(mapItems(index, "old"), index), index, "old"),
    ).toEqual([]);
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

describe("the timeline", () => {
  const timeline = () => timelineOf(makeVisualTracker().items, TODAY);

  it("runs six weeks from Monday", () => {
    const t = timeline();
    expect(t.start).toBe("2026-12-07");
    expect(t.weeks).toHaveLength(6);
    expect(t.weeks[5]).toBe("2027-01-11");
    expect(t.today).toBe(3);
  });

  it("shows a moved date against its baseline", () => {
    const pad = timeline().rows.find((r) => r.item.id === V.pad);
    expect(pad?.moves).toEqual([
      { kind: "finish", baseline: "2026-12-16", now: "2026-12-20", days: 4 },
    ]);
    expect(pad?.baseline).toEqual({ from: 7, to: 9 });
    expect([pad?.from, pad?.to]).toEqual([7, 13]);
  });

  it("holds each milestone in the six weeks, and counts the rest", () => {
    const t = timeline();
    const milestones = t.rows.filter((r) => r.milestone).map((r) => r.item.id);
    expect(milestones).toEqual([V.frame, V.inspect]);
    expect(t.rows.map((r) => r.item.id)).not.toContain(V.later);
    expect(t.outside).toBe(1);
    // Open tasks with no date: the quote, paint, door, screws, and the beds.
    expect(t.undated).toBe(5);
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
