import { HttpResponse, http } from "msw";
import type {
  AreaViewResponse,
  ChangeResponse,
  CostLineOut,
  CostLinesResponse,
  FirstViewLine,
  FirstViewResponse,
  PersonResponse,
  TrackerResponse,
  WorkItemResponse,
} from "@/api/generated/model";
import { ALICE_ID, BOB_ID } from "@/test/house-fixtures";
import { server } from "@/test/server";

export { ALICE_ID, BOB_ID };

export const IDS = {
  shed: "10000000-0000-0000-0000-000000000001",
  pad: "10000000-0000-0000-0000-000000000002",
  roof: "10000000-0000-0000-0000-000000000003",
  metal: "10000000-0000-0000-0000-000000000004",
  shingle: "10000000-0000-0000-0000-000000000005",
  sheets: "10000000-0000-0000-0000-000000000006",
  shingles: "10000000-0000-0000-0000-000000000007",
  quote: "10000000-0000-0000-0000-000000000008",
  fence: "10000000-0000-0000-0000-000000000009",
  firm: "20000000-0000-0000-0000-000000000001",
  yard: "30000000-0000-0000-0000-000000000001",
};

export const PERSONS: PersonResponse[] = [
  {
    id: ALICE_ID,
    name: "Alice",
    adjustment_account: "",
    theme_preference: "system",
    chat_voice: "",
    apple_linked: false,
  },
  {
    id: BOB_ID,
    name: "Bob",
    adjustment_account: "",
    theme_preference: "system",
    chat_voice: "",
    apple_linked: false,
  },
];

function makeLine(overrides: Partial<FirstViewLine> = {}): FirstViewLine {
  return {
    id: IDS.pad,
    type: "task",
    title: "Pour the pad",
    state: "ready",
    project_id: IDS.shed,
    project_title: "Build the shed",
    when: "2026-12-20",
    detail: null,
    status_by: "Alice",
    status_source: "email",
    status_at: "2026-12-03T10:00:00Z",
    stale: false,
    flags: [],
    ...overrides,
  };
}

export function makeFirstView(
  overrides: Partial<FirstViewResponse> = {},
): FirstViewResponse {
  return {
    as_of: "2026-12-10T08:00:00Z",
    priority_list_id: "40000000-0000-0000-0000-000000000001",
    priority_list_writer_id: ALICE_ID,
    priority_list_written_at: "2026-12-09T08:00:00Z",
    steps: [
      {
        position: 1,
        text: "Get the shed going",
        projects: [
          makeLine({
            id: IDS.shed,
            type: "project",
            title: "Build the shed",
            state: "not_started",
            project_id: null,
            project_title: null,
            when: null,
          }),
        ],
      },
    ],
    decisions_due: {
      lines: [
        makeLine({
          id: IDS.roof,
          type: "decision",
          title: "Shed roof",
          state: "open",
          when: "2026-12-15",
          detail: "4 items follow from it",
        }),
      ],
      more: 0,
    },
    mine: {
      lines: [
        makeLine(),
        ...Array.from({ length: 6 }, (_, n) =>
          makeLine({
            id: `50000000-0000-0000-0000-00000000000${n + 1}`,
            title: `Extra job ${n + 1}`,
          }),
        ),
      ],
      more: 0,
    },
    waiting: {
      lines: [
        makeLine({
          id: IDS.quote,
          title: "Fence quote",
          state: "waiting",
          project_id: IDS.fence,
          project_title: "Fix the fence",
          when: null,
          detail: "Oak Fence Co",
          status_by: "checker",
          status_source: "the firm's reply",
          stale: true,
          flags: ["waiting_overdue"],
        }),
      ],
      more: 0,
    },
    firm_dues: { lines: [], more: 0 },
    held: 1,
    agent_changes: 2,
    captures: [],
    ...overrides,
  };
}

export function makeItem(
  overrides: Partial<WorkItemResponse> = {},
): WorkItemResponse {
  return {
    id: IDS.pad,
    type: "task",
    title: "Pour the pad",
    parent_id: IDS.shed,
    status: "open",
    state: "ready",
    flags: [],
    health: null,
    forecast: null,
    undated: 0,
    decide_by: null,
    starts_after: null,
    baseline_start: null,
    baseline_finish: null,
    owner_person_id: null,
    doer_party_id: null,
    waiting_on_party_id: null,
    asked_on: null,
    expect_by: null,
    target: null,
    firm_due: null,
    firm_due_set_by_party_id: null,
    miss_cost: null,
    lead_time_days: null,
    area_key: null,
    area: null,
    shared_with: null,
    notes: "",
    pick: null,
    decided_by: null,
    outcome: null,
    fallback_option_id: null,
    merged_into_id: null,
    dates: [],
    blocker_ids: [],
    place_ids: [],
    created_at: "2026-12-01T00:00:00Z",
    ...overrides,
  };
}

/** A shed project with a task, and a roof decision with two options and their work. */
export function makeTracker(): TrackerResponse {
  return {
    as_of: "2026-12-10T08:00:00Z",
    items: [
      makeItem({
        id: IDS.shed,
        type: "project",
        title: "Build the shed",
        parent_id: null,
        state: "not_started",
        health: "on_track",
        owner_person_id: ALICE_ID,
        target: "2027-03-01",
      }),
      makeItem({
        dates: [
          {
            kind: "finish",
            value: "2026-12-20",
            source: "the plan",
            confirmed_on: "2026-12-01",
          },
        ],
        blocker_ids: [IDS.roof],
        place_ids: [IDS.yard],
      }),
      makeItem({
        id: IDS.roof,
        type: "decision",
        title: "Shed roof",
        state: "open",
        pick: "one",
        owner_person_id: ALICE_ID,
        decide_by: "2026-12-15",
        fallback_option_id: IDS.shingle,
        created_at: "2026-12-01T00:00:01Z",
      }),
      makeItem({
        id: IDS.metal,
        type: "option",
        title: "Metal roof",
        parent_id: IDS.roof,
        state: "inactive",
        created_at: "2026-12-01T00:00:02Z",
      }),
      makeItem({
        id: IDS.shingle,
        type: "option",
        title: "Shingle roof",
        parent_id: IDS.roof,
        state: "inactive",
        created_at: "2026-12-01T00:00:03Z",
      }),
      makeItem({
        id: IDS.sheets,
        title: "Order metal sheets",
        parent_id: IDS.metal,
        state: "inactive",
      }),
      makeItem({
        id: IDS.shingles,
        title: "Order shingles",
        parent_id: IDS.shingle,
        state: "inactive",
      }),
    ],
    links: [
      {
        id: "50000000-0000-0000-0000-000000000001",
        item_id: IDS.pad,
        blocker_id: IDS.roof,
      },
    ],
    parties: [
      {
        id: IDS.firm,
        name: "Oak Fence Co",
        kind: "firm",
        other_names: [],
        member_of_id: null,
        reach_by_id: null,
        trade: "Fences",
        license: null,
        referred_by_id: null,
        person_id: null,
      },
    ],
    places: [
      {
        id: IDS.yard,
        name: "Back yard",
        other_names: [],
        part_of_id: null,
        area_key: null,
      },
    ],
  };
}

export function makeChange(
  overrides: Partial<ChangeResponse> = {},
): ChangeResponse {
  return {
    id: "60000000-0000-0000-0000-000000000001",
    record_table: "work_items",
    record_id: IDS.pad,
    at: "2026-12-09T10:00:00Z",
    actor_kind: "person",
    person_id: ALICE_ID,
    for_person_id: null,
    token_name: null,
    agent_label: null,
    channel: "web",
    field: "status",
    value_read: null,
    old_value: "open",
    new_value: "on_hold",
    why: "Rain all week",
    source: null,
    state: "applied",
    reverses_change_id: null,
    settled_by_person_id: null,
    settled_at: null,
    settled_outcome: null,
    ...overrides,
  };
}

/** Serve the Work reads: the first view, the tracker, the people, and empty lists. */
/** A cost line from the plan model, with no figures unless given. */
export function makeCostLine(
  overrides: Partial<CostLineOut> = {},
): CostLineOut {
  return {
    line_key: "L1",
    area_key: "yard",
    item_ref: null,
    label: "Metal sheets",
    low: null,
    high: null,
    basis: null,
    committed: null,
    paid: null,
    forecast: null,
    payee: null,
    ...overrides,
  };
}

/** The roof decision's cost lines: Metal roof has two, Shingle roof one. */
export function makeRoofCosts(): CostLinesResponse {
  return {
    as_of: "2026-12-01",
    groups: [
      {
        item_id: IDS.metal,
        title: "Metal roof",
        status: "open",
        dropped: false,
        lines: [
          makeCostLine({
            line_key: "L1",
            label: "Metal sheets",
            low: "1200.00",
            high: "1800.00",
            basis: "quote",
            forecast: "1500.00",
          }),
          makeCostLine({
            line_key: "L2",
            label: "Flashing kit",
            low: "150.00",
            high: "250.00",
            committed: "180.00",
            forecast: "200.00",
          }),
        ],
        low: "1350.00",
        high: "2050.00",
        committed: "180.00",
        forecast: "1700.00",
      },
      {
        item_id: IDS.shingle,
        title: "Shingle roof",
        status: "dropped",
        dropped: true,
        lines: [
          makeCostLine({
            line_key: "L3",
            label: "Shingle bundles",
            low: "900.00",
            high: "1100.00",
          }),
        ],
        low: "900.00",
        high: "1100.00",
        committed: "0",
        forecast: "0",
      },
    ],
    low: "2250.00",
    high: "3150.00",
    committed: "180.00",
    forecast: "1700.00",
  };
}

/** No snapshot from the plan model yet. */
const NO_COSTS: CostLinesResponse = {
  as_of: null,
  groups: [],
  low: "0",
  high: "0",
  committed: "0",
  forecast: "0",
};

export const NO_AREAS: AreaViewResponse = { as_of: null, areas: [] };

export function serveWork({
  firstView = makeFirstView(),
  tracker = makeTracker(),
  history = [] as ChangeResponse[],
  held = [] as ChangeResponse[],
  agent = [] as ChangeResponse[],
  areas = NO_AREAS,
  costs = NO_COSTS,
} = {}) {
  server.use(
    http.get("/api/v1/work", () => HttpResponse.json(firstView)),
    http.get("/api/v1/work/tracker", () => HttpResponse.json(tracker)),
    http.get("/api/v1/persons/", () => HttpResponse.json(PERSONS)),
    http.get("/api/v1/work/records/:id/history", () =>
      HttpResponse.json(history),
    ),
    http.get("/api/v1/work/held", () => HttpResponse.json(held)),
    http.get("/api/v1/work/agent-changes", () => HttpResponse.json(agent)),
    http.get("/api/v1/work/areas", () => HttpResponse.json(areas)),
    http.get("/api/v1/work/items/:id/cost-lines", () =>
      HttpResponse.json(costs),
    ),
  );
}

/** A refused write, as the API sends one. */
export function refusal(code: string, message: string) {
  return HttpResponse.json({ error: { code, message } }, { status: 422 });
}
