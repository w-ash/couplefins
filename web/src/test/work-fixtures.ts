import { HttpResponse, http } from "msw";
import type {
  AgentChangeResponse,
  AreaViewResponse,
  ChangeResponse,
  CostLineOut,
  CostLinesResponse,
  FirstViewLine,
  FirstViewResponse,
  HistoryEntryResponse,
  HistoryResponse,
  ProjectPageResponse,
  ProjectRowResponse,
  TrackerResponse,
  WorkItemResponse,
} from "@/api/generated/model";
import { ALICE_ID, PERSONS } from "@/test/persons";
import { server } from "@/test/server";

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

export function makeLine(
  overrides: Partial<FirstViewLine> = {},
): FirstViewLine {
  return {
    id: IDS.pad,
    type: "task",
    title: "Pour the pad",
    project_id: IDS.shed,
    status: "open",
    meta: "Build the shed · Due Dec 20",
    late: false,
    badge: null,
    waits: null,
    after: null,
    asked: null,
    flag: null,
    status_note: null,
    can_mark_done: true,
    can_answer: false,
    ...overrides,
  };
}

export function makeFirstView(
  overrides: Partial<FirstViewResponse> = {},
): FirstViewResponse {
  return {
    as_of: "2026-12-10T08:00:00Z",
    needs_you: [
      makeLine({
        late: true,
        badge: "Late",
        waits: "After: Shed roof",
        after: {
          id: IDS.roof,
          type: "decision",
          title: "Shed roof",
          project_id: IDS.shed,
        },
        flag: "Finish date Dec 8 passed. Still on? New date?",
        status_note: "checker · photo · Dec 9",
      }),
      ...Array.from({ length: 6 }, (_, n) =>
        makeLine({
          id: `50000000-0000-0000-0000-00000000000${n + 1}`,
          title: `Extra job ${n + 1}`,
          meta: "Build the shed",
        }),
      ),
    ],
    to_decide: [
      makeLine({
        id: IDS.roof,
        type: "decision",
        title: "Shed roof",
        meta: "Build the shed · Decide by Dec 15 · 2 tasks wait on it",
        can_mark_done: false,
      }),
    ],
    ours_to_decide: [
      makeLine({
        id: IDS.metal,
        type: "decision",
        title: "Gate colour",
        meta: "Fix the fence",
        project_id: IDS.fence,
        can_mark_done: false,
      }),
    ],
    blocked_decisions: "1 more waits on other items",
    priority_list: {
      id: "40000000-0000-0000-0000-000000000001",
      writer_person_id: ALICE_ID,
      written_at: "2026-12-09T08:00:00Z",
      steps: [
        { position: 1, text: "Get the shed going", item_ids: [IDS.shed] },
      ],
    },
    priority_note: "Projects follow Alice's priority list of Dec 9.",
    projects: [
      {
        heading: "Get the shed going",
        projects: [
          {
            id: IDS.shed,
            title: "Build the shed",
            meta: "Underway · On track · Forecast Dec 20",
            late: false,
            done: 1,
            total: 4,
            progress: "1 of 4 tasks done",
            flag: null,
          },
        ],
      },
      {
        heading: "Other projects",
        projects: [
          {
            id: IDS.fence,
            title: "Fix the fence",
            meta: "Not started · Not known: 1 task has no date",
            late: false,
            done: 0,
            total: 1,
            progress: null,
            flag: null,
          },
        ],
      },
    ],
    waiting: [
      makeLine({
        id: IDS.quote,
        title: "Fence quote",
        project_id: IDS.fence,
        meta: "Fix the fence",
        asked: "Waits on Oak Fence Co, asked Dec 1",
        can_mark_done: false,
      }),
    ],
    firm_dues: [],
    finished: [
      {
        id: "10000000-0000-0000-0000-00000000000a",
        title: "Agree the house rules",
        meta: "3 decisions · 1 task",
      },
    ],
    none_recorded: "None recorded: firm dues.",
    imported: null,
    agent_changes: 2,
    agent_line: "2 agent changes on your items",
    captures: [],
    others_captures: null,
    handled_captures: [],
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
    resolved: false,
    flag: null,
    ask: null,
    decider: null,
    settled_by: [],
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
        decider: "Either of us decides",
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
    role: null,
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

/** An entry of a record's history: Alice put it on hold, unless told otherwise. */
export function makeEntry(
  overrides: Partial<HistoryEntryResponse> = {},
): HistoryEntryResponse {
  return {
    at: "2026-12-09T10:00:00Z",
    day: "Dec 9",
    headline: "Put on hold",
    details: [],
    why: "Rain all week",
    by: "Alice",
    state: null,
    changes: [makeChange()],
    ...overrides,
  };
}

/** A row of a project page: `line` as `makeLine` takes it, with no facts or reason. */
export function makeRow(
  line: Partial<FirstViewLine> = {},
  adds: Partial<Omit<ProjectRowResponse, "line">> = {},
): ProjectRowResponse {
  return { line: makeLine(line), facts: [], reason: null, ...adds };
}

/** The shed's project page: its line, then Pour the pad and Shed roof next, one task done. */
export function makeProjectPage(
  overrides: Partial<ProjectPageResponse> = {},
): ProjectPageResponse {
  return {
    project: {
      id: IDS.shed,
      title: "Build the shed",
      meta: "Not started · Not known: 1 task has no date",
      late: false,
      done: 1,
      total: 3,
      progress: "1 of 3 tasks done",
      flag: null,
    },
    facts: "Owner Alice · Target Mar 1",
    next: [
      makeRow(
        {
          meta: "Due Dec 20",
          waits: "After: Shed roof",
          after: {
            id: IDS.roof,
            type: "decision",
            title: "Shed roof",
            project_id: IDS.shed,
          },
        },
        {
          facts: [
            { label: "Where", value: "Back yard" },
            { label: "Finish", value: "Dec 20 (the plan)" },
          ],
        },
      ),
      makeRow({
        id: IDS.roof,
        type: "decision",
        title: "Shed roof",
        meta: "Decide by Dec 15 · 2 tasks wait on it",
        can_mark_done: false,
      }),
    ],
    waiting: [],
    settled: [
      makeRow({
        id: "10000000-0000-0000-0000-000000000010",
        title: "Clear the site",
        status: "done",
        meta: "Done Dec 9",
        can_mark_done: false,
      }),
    ],
    settled_heading: "Done",
    ...overrides,
  };
}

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

const NO_AREAS: AreaViewResponse = { as_of: null, areas: [] };

/** Serve the Work reads: the first view, the tracker, the people, and empty lists. */
export function serveWork({
  firstView = makeFirstView(),
  tracker = makeTracker(),
  history = [] as HistoryEntryResponse[],
  agentsNote = null as string | null,
  agent = [] as AgentChangeResponse[],
  areas = NO_AREAS,
  costs = NO_COSTS,
  projectPage = makeProjectPage(),
} = {}) {
  server.use(
    http.get("/api/v1/work/projects/:id", () => HttpResponse.json(projectPage)),
    http.get("/api/v1/work", () => HttpResponse.json(firstView)),
    http.get("/api/v1/work/tracker", () => HttpResponse.json(tracker)),
    http.get("/api/v1/persons/", () => HttpResponse.json(PERSONS)),
    http.get("/api/v1/work/records/:id/history", () =>
      HttpResponse.json<HistoryResponse>({
        entries: history,
        agents_note: agentsNote,
      }),
    ),
    http.get("/api/v1/work/agent-changes", () => HttpResponse.json(agent)),
    http.get("/api/v1/ownership/areas", () => HttpResponse.json(areas)),
    http.get("/api/v1/ownership/items/:id/cost-lines", () =>
      HttpResponse.json(costs),
    ),
  );
}

/** The tracker read failing, as the API sends a server error. */
export function trackerDown() {
  return http.get("/api/v1/work/tracker", () =>
    HttpResponse.json(
      { error: { code: "INTERNAL_ERROR", message: "The tracker is down." } },
      { status: 500 },
    ),
  );
}

/** A refused write, as the API sends one. */
export function refusal(code: string, message: string) {
  return HttpResponse.json({ error: { code, message } }, { status: 422 });
}
