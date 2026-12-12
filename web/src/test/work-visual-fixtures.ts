import type {
  AreaTrendResponse,
  FirstViewResponse,
  ItemDateResponse,
  TrackerResponse,
} from "@/api/generated/model";
import { ALICE_ID, BOB_ID } from "@/test/persons";
import { makeFirstView, makeItem } from "@/test/work-fixtures";

/** Invented work for the Work views: a chain across projects, dated work, a decision. */
export const V = {
  shed: "70000000-0000-0000-0000-000000000001",
  pad: "70000000-0000-0000-0000-000000000002",
  fence: "70000000-0000-0000-0000-000000000003",
  quote: "70000000-0000-0000-0000-000000000004",
  paint: "70000000-0000-0000-0000-000000000005",
  oldPaint: "70000000-0000-0000-0000-000000000006",
  door: "70000000-0000-0000-0000-000000000007",
  oldDoor: "70000000-0000-0000-0000-000000000008",
  frame: "70000000-0000-0000-0000-000000000009",
  inspect: "70000000-0000-0000-0000-00000000000a",
  later: "70000000-0000-0000-0000-00000000000b",
  loose: "70000000-0000-0000-0000-00000000000c",
  beds: "70000000-0000-0000-0000-000000000010",
  raised: "70000000-0000-0000-0000-000000000011",
  spiral: "70000000-0000-0000-0000-000000000012",
  pond: "70000000-0000-0000-0000-000000000013",
  build: "70000000-0000-0000-0000-000000000014",
  stones: "70000000-0000-0000-0000-000000000015",
  dig: "70000000-0000-0000-0000-000000000016",
  yard: "80000000-0000-0000-0000-000000000001",
  bench: "80000000-0000-0000-0000-000000000002",
  garage: "80000000-0000-0000-0000-000000000003",
};

/** Today in every fixture: a Thursday, so the six weeks run Dec 7 to Jan 17. */
export const TODAY = "2026-12-10";

function dates(
  values: Partial<Record<ItemDateResponse["kind"], string>>,
): ItemDateResponse[] {
  return Object.entries(values).map(([kind, value]) => ({
    kind: kind as ItemDateResponse["kind"],
    value,
    source: "the plan",
    confirmed_on: null,
  }));
}

let order = 0;
function at(): string {
  order += 1;
  return `2026-12-01T00:00:${String(order).padStart(2, "0")}Z`;
}

export function makeVisualTracker(): TrackerResponse {
  order = 0;
  const items = [
    makeItem({
      id: V.shed,
      type: "project",
      title: "Build the shed",
      parent_id: null,
      state: "not_started",
      owner_person_id: ALICE_ID,
      created_at: at(),
    }),
    makeItem({
      id: V.fence,
      type: "project",
      title: "Fix the fence",
      parent_id: null,
      state: "underway",
      owner_person_id: BOB_ID,
      // Runs past both edges of the six weeks.
      dates: dates({ start: "2026-11-20", finish: "2027-02-01" }),
      created_at: at(),
    }),
    // A task waiting on another project's finish, with a date moved from its baseline.
    makeItem({
      id: V.pad,
      title: "Pour the pad",
      parent_id: V.shed,
      state: "blocked",
      blocker_ids: [V.fence],
      place_ids: [V.yard],
      dates: dates({ start: "2026-12-14", finish: "2026-12-20" }),
      baseline_start: "2026-12-14",
      baseline_finish: "2026-12-16",
      created_at: at(),
    }),
    makeItem({
      id: V.quote,
      title: "Fence quote",
      parent_id: V.fence,
      state: "waiting",
      place_ids: [V.yard],
      created_at: at(),
    }),
    // Two links to items that ended without the work: both broken.
    makeItem({
      id: V.oldPaint,
      title: "Order the old paint",
      parent_id: V.shed,
      status: "dropped",
      state: "dropped",
      resolved: true,
      created_at: at(),
    }),
    makeItem({
      id: V.paint,
      title: "Paint the shed",
      parent_id: V.shed,
      state: "ready",
      blocker_ids: [V.oldPaint],
      place_ids: [V.bench],
      created_at: at(),
    }),
    makeItem({
      id: V.oldDoor,
      title: "Pick a door",
      parent_id: V.shed,
      status: "merged",
      state: "merged",
      resolved: true,
      merged_into_id: V.paint,
      created_at: at(),
    }),
    makeItem({
      id: V.door,
      title: "Hang the door",
      parent_id: V.shed,
      state: "ready",
      blocker_ids: [V.oldDoor],
      created_at: at(),
    }),
    // Milestones: a finish with no start, and a start equal to its finish.
    makeItem({
      id: V.frame,
      title: "Frame done",
      parent_id: V.shed,
      state: "ready",
      dates: dates({ finish: "2026-12-22" }),
      baseline_finish: "2026-12-22",
      created_at: at(),
    }),
    makeItem({
      id: V.inspect,
      title: "Inspection",
      parent_id: V.shed,
      state: "ready",
      dates: dates({ start: "2027-01-05", finish: "2027-01-05" }),
      baseline_start: "2027-01-05",
      baseline_finish: "2027-01-05",
      created_at: at(),
    }),
    // A milestone after the six weeks, and a task with no dates.
    makeItem({
      id: V.later,
      title: "Final walk-through",
      parent_id: V.shed,
      state: "ready",
      dates: dates({ finish: "2027-02-20" }),
      created_at: at(),
    }),
    makeItem({
      id: V.loose,
      title: "Sort the screws",
      parent_id: V.shed,
      state: "ready",
      created_at: at(),
    }),
    // A "pick any" decision: one option chosen, one pending, one dropped.
    makeItem({
      id: V.beds,
      type: "decision",
      title: "Garden beds",
      parent_id: V.shed,
      state: "open",
      pick: "any",
      owner_person_id: ALICE_ID,
      created_at: at(),
    }),
    makeItem({
      id: V.raised,
      type: "option",
      title: "Raised beds",
      parent_id: V.beds,
      status: "decided",
      state: "decided",
      resolved: true,
      // Settled: at no place's open work, and no open item outside the six weeks.
      place_ids: [V.garage],
      dates: dates({ finish: "2027-03-01" }),
      created_at: at(),
    }),
    makeItem({
      id: V.spiral,
      type: "option",
      title: "Herb spiral",
      parent_id: V.beds,
      state: "inactive",
      created_at: at(),
    }),
    makeItem({
      id: V.pond,
      type: "option",
      title: "Small pond",
      parent_id: V.beds,
      status: "dropped",
      state: "dropped",
      resolved: true,
      created_at: at(),
    }),
    makeItem({
      id: V.build,
      title: "Build the beds",
      parent_id: V.raised,
      state: "ready",
      created_at: at(),
    }),
    makeItem({
      id: V.stones,
      title: "Gather stones",
      parent_id: V.spiral,
      state: "inactive",
      created_at: at(),
    }),
    makeItem({
      id: V.dig,
      title: "Dig the pond",
      parent_id: V.pond,
      status: "dropped",
      state: "dropped",
      resolved: true,
      created_at: at(),
    }),
  ];
  return {
    as_of: `${TODAY}T12:00:00Z`,
    items,
    links: items.flatMap((i) =>
      i.blocker_ids.map((b, n) => ({
        id: `${i.id}-${n}`,
        item_id: i.id,
        blocker_id: b,
      })),
    ),
    parties: [],
    places: [
      {
        id: V.yard,
        name: "Back yard",
        other_names: [],
        part_of_id: null,
        area_key: "yard",
      },
      {
        id: V.bench,
        name: "Potting bench",
        other_names: [],
        part_of_id: V.yard,
        area_key: null,
      },
      {
        id: V.garage,
        name: "Garage",
        other_names: [],
        part_of_id: null,
        area_key: null,
      },
    ],
  };
}

/** The first view's projects for the visual tracker: the fence first, then the shed. */
export function makeVisualFirstView(): FirstViewResponse {
  const project = (id: string, title: string) => ({
    id,
    title,
    meta: "Underway",
    late: false,
    done: 0,
    total: 1,
    progress: "0 of 1 task done",
    flag: null,
  });
  return makeFirstView({
    projects: [
      {
        heading: null,
        projects: [
          project(V.fence, "Fix the fence"),
          project(V.shed, "Build the shed"),
        ],
      },
    ],
  });
}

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
