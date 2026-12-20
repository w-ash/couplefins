/**
 * Record reads of the invented house, one builder per kind, for Vitest and the dev
 * fixture route. Alice and Bob renovate; the firms are invented. Each builder takes
 * overrides on top of its record.
 */
import type {
  ActionOut,
  AvatarOut,
  CellKind,
  CellOut,
  ChangeResponse,
  FieldOut,
  HistoryResponse,
  ItemFormOut,
  ItemStatus,
  ListEntryOut,
  OptionOut,
  PickerChoiceOut,
  PickersResponse,
  RecordListOut,
  RecordResponse,
  TreeNodeOut,
} from "@/api/generated/model";

/** Ids of the house's records, stable across runs. */
export const IDS = {
  project: "00000000-0000-4000-8000-000000000001",
  task: "00000000-0000-4000-8000-000000000002",
  decision: "00000000-0000-4000-8000-000000000003",
  firm: "00000000-0000-4000-8000-000000000004",
  place: "00000000-0000-4000-8000-000000000005",
  phase: "00000000-0000-4000-8000-000000000006",
  optionA: "00000000-0000-4000-8000-000000000007",
  optionB: "00000000-0000-4000-8000-000000000008",
  optionC: "00000000-0000-4000-8000-000000000009",
  alice: "00000000-0000-4000-8000-00000000000a",
  bob: "00000000-0000-4000-8000-00000000000b",
  attic: "00000000-0000-4000-8000-00000000000c",
  house: "00000000-0000-4000-8000-00000000000d",
  painter: "00000000-0000-4000-8000-00000000000e",
  kitchen: "00000000-0000-4000-8000-00000000000f",
} as const;

const step = (n: number) =>
  `00000000-0000-4000-8000-0000000001${String(n).padStart(2, "0")}`;

const text = (words: string, extra: Partial<CellOut> = {}): CellOut => ({
  text: words,
  value: words,
  ...extra,
});
/** Each field's cell kind by its key, as the server words it; any other is text. */
const FIELD_KINDS: Record<string, CellKind> = {
  who: "who",
  owner: "who",
  reach_by: "who",
  due: "date",
  expect_by: "date",
  target: "date",
  changed: "date",
  forecast: "date",
  decide_by: "date",
  starts_on: "date",
  ends_on: "date",
  progress: "progress",
  waiting_work: "count",
  health: "status",
};

/** A field as the record read sends it. */
export const field = (key: string, label: string, cell: CellOut): FieldOut => ({
  key,
  label,
  kind: FIELD_KINDS[key] ?? "text",
  cell,
});

/** An action that sets an item's status, expecting the one it has, as the read sends it. */
export const statusAction = (
  key: "done" | "reopen" | "yes" | "no",
  label: string,
  id: string,
  to: ItemStatus,
  from: ItemStatus,
  primary = false,
): ActionOut => ({
  key,
  label,
  target_id: id,
  primary,
  defaults: { status: to },
  expect_status: from,
});

/** A task's Done circle at `status`: Reopen when done, else Mark done. */
export function doneToggle(id: string, status: ItemStatus): ActionOut {
  const done = status === "done";
  return statusAction(
    done ? "reopen" : "done",
    done ? "Reopen" : "Mark done",
    id,
    done ? "open" : "done",
    status,
  );
}

/** Yes and No to a Proposed item. */
export const answers = (id: string): ActionOut[] => [
  statusAction("yes", "Yes", id, "open", "proposed", true),
  statusAction("no", "No", id, "dropped", "proposed"),
];
/** Who does or owns a thing: a person, the two of them, or a firm by its name. */
export type Who = "Alice" | "Bob" | "Both of us" | "Either of us" | string;

const AVATARS: Record<string, AvatarOut> = {
  Alice: { initials: "A", tone: "person_0" },
  Bob: { initials: "B", tone: "person_1" },
  "Both of us": { initials: "A+B", tone: "both" },
  "Either of us": { initials: "A/B", tone: "both" },
};

/** Who's avatar, as the server sends it; a firm's is its first letter. */
export const avatarOf = (who: Who): AvatarOut =>
  AVATARS[who] ?? { initials: who.charAt(0), tone: "firm" };

const alice = avatarOf("Alice");
const bob = avatarOf("Bob");
const firm = avatarOf("Summit Roofing");

const link = {
  project: { kind: "project", id: IDS.project },
  task: { kind: "task", id: IDS.task },
  decision: { kind: "decision", id: IDS.decision },
  firm: { kind: "party", id: IDS.firm },
  painter: { kind: "party", id: IDS.painter },
  place: { kind: "place", id: IDS.place },
  attic: { kind: "place", id: IDS.attic },
  house: { kind: "place", id: IDS.house },
  kitchen: { kind: "project", id: IDS.kitchen },
  phase: { kind: "phase", id: IDS.phase },
} as const;

const STATUS = {
  late: text("Late", { tone: "destructive" }),
  ready: text("Ready", { tone: "primary" }),
  waiting: text("Waiting", { tone: "warning" }),
  done: text("Done", { tone: "muted" }),
  open: text("Open", { tone: "muted" }),
  toDecide: text("To decide", { tone: "warning" }),
  proposed: text("Proposed", { tone: "muted" }),
  underway: text("Underway", { tone: "primary" }),
  notStarted: text("Not started", { tone: "muted" }),
} as const;

const entry = (
  n: number,
  title: string,
  status: CellOut,
  done = false,
  type: ListEntryOut["type"] = "task",
): ListEntryOut => ({
  link: { kind: type === "decision" ? "decision" : "task", id: step(n) },
  title,
  type,
  done,
  status,
  avatar: null,
});

/** The places of the task and the project, as the read lists them. */
const PLACES: ListEntryOut[] = [
  {
    link: link.place,
    title: "Roof",
    type: "place",
    done: false,
    status: null,
    avatar: { initials: "R", tone: "place" },
  },
  {
    link: link.attic,
    title: "Attic",
    type: "place",
    done: false,
    status: null,
    avatar: { initials: "A", tone: "place" },
  },
];

const list = (
  key: string,
  title: string,
  entries: ListEntryOut[],
  extra: Partial<RecordListOut> = {},
): RecordListOut => ({
  key,
  title,
  entries,
  more: null,
  empty: null,
  ...extra,
});

const itemForm = (extra: Partial<ItemFormOut>): ItemFormOut => ({
  form_kind: "item",
  type: "task",
  parent_id: IDS.project,
  status: "open",
  dates: [],
  ...extra,
});

const choice = (
  value: string,
  label: string,
  detail: string | null = null,
  kind: string | null = null,
): PickerChoiceOut => ({
  value,
  label,
  detail,
  kind,
  color: null,
  avatar: null,
});

const base = {
  done: false,
  toggle: null,
  avatar: null,
  color: null,
  flags: [],
  notes: null,
  lists: [],
  history_count: 0,
  blockers: [],
  places: [],
  blocker_choices: [],
  pick: null,
  options: [],
  tree: null,
};

/** A late task that waits on a firm whose reply is overdue. */
export function taskRecord(over: Partial<RecordResponse> = {}): RecordResponse {
  return {
    ...base,
    id: IDS.task,
    kind: "tasks",
    type: "task",
    title: "Book a start date",
    crumbs: [{ words: "Roof", link: link.project }],
    status: STATUS.late,
    flags: [{ words: "Reply overdue", tone: "destructive" }],
    done: false,
    toggle: doneToggle(IDS.task, "open"),
    actions: [
      {
        key: "chased",
        label: "Chased today",
        primary: true,
        defaults: { asked_on: "2026-12-17" },
      },
      { key: "change", label: "Change" },
      { key: "dates", label: "Dates" },
      { key: "links", label: "Comes after and places" },
    ],
    fields: [
      field(
        "who",
        "Who",
        text("Summit Roofing", {
          link: link.firm,
          avatar: firm,
          detail: "Roofer",
        }),
      ),
      field("owner", "Owner", text("Alice", { avatar: alice })),
      field("due", "Due", text("Dec 9", { tone: "destructive" })),
      // Who names the firm, so the wait says only when it was asked.
      field("waits", "Waits on", text("Asked Dec 2", { link: link.firm })),
      // Asked plus the lead time; the Reply overdue flag says it is late.
      field("expect_by", "Expected", text("Dec 16")),
      field("lead_time", "Lead time", text("14 days")),
      field("project", "Project", text("Roof", { link: link.project })),
      field("phase", "Phase", text("Before move-in", { link: link.phase })),
      field("changed", "Changed", text("Dec 12", { detail: "Bob" })),
    ],
    notes:
      "They asked for photos of the flashing first.\nBob sent them on Dec 2.",
    lists: [
      list("after", "Comes after", [
        entry(1, "Pick the shingle color", STATUS.done, true),
      ]),
      list("blocks", "Blocks", [
        entry(3, "Patch the attic ceiling", STATUS.waiting),
        entry(4, "Paint the attic", STATUS.waiting),
      ]),
      // Two places are listed, not a field.
      list("places", "Places", PLACES),
    ],
    history_count: 4,
    form: itemForm({
      title: "Book a start date",
      doer_party_id: IDS.firm,
      owner_person_id: IDS.alice,
      waiting_on_party_id: IDS.firm,
      asked_on: "2026-12-02",
      expect_by: "2026-12-16",
      lead_time_days: 14,
      notes: "They asked for photos of the flashing first.",
      dates: [
        {
          kind: "finish",
          value: "2026-12-09",
          source: "Plan",
          confirmed_on: null,
        },
      ],
    }),
    blockers: [
      {
        record_id: step(90),
        link: { kind: "task", id: step(1) },
        title: "Pick the shingle color",
      },
    ],
    places: [
      { record_id: step(91), link: link.place, title: "Roof" },
      { record_id: step(92), link: link.attic, title: "Attic" },
    ],
    blocker_choices: [
      choice(step(2), "Order the shingles", "Roof", "task"),
      choice(step(3), "Patch the attic ceiling", "Roof", "task"),
    ],
    ...over,
  };
}

const option = (
  id: string,
  title: string,
  status: CellOut,
  extra: Partial<OptionOut> = {},
): OptionOut => ({
  id,
  title,
  status,
  fallback: false,
  work_words: null,
  actions: [],
  ...extra,
});

const node = (
  id: string,
  title: string,
  type: TreeNodeOut["type"],
  parent: string,
  status: CellOut,
  done = false,
): TreeNodeOut => ({
  id,
  title,
  type,
  parent_id: parent,
  status,
  done,
});

/**
 * An open decision with three options: one the fallback, with work under it (one step
 * done), and one proposed.
 */
export function decisionRecord(
  over: Partial<RecordResponse> = {},
): RecordResponse {
  return {
    ...base,
    id: IDS.decision,
    kind: "decisions",
    type: "decision",
    title: "Which shingles go on the roof?",
    crumbs: [{ words: "Roof", link: link.project }],
    status: STATUS.toDecide,
    done: false,
    actions: [
      { key: "choose", label: "Choose", primary: true },
      { key: "change", label: "Change" },
      {
        key: "add_option",
        label: "Add an option",
        defaults: { parent_id: IDS.decision, type: "option" },
      },
      { key: "dates", label: "Dates" },
      { key: "links", label: "Comes after and places" },
    ],
    fields: [
      field(
        "who",
        "Who",
        text("Alice and Bob", { avatar: { initials: "A+B", tone: "both" } }),
      ),
      field("owner", "Owner", text("Bob", { avatar: bob })),
      field("decide_by", "Due", text("Dec 20")),
      field("waiting_work", "Tasks waiting", text("2", { value: 2 })),
      field("project", "Project", text("Roof", { link: link.project })),
      field("phase", "Phase", text("Before move-in", { link: link.phase })),
      field("changed", "Changed", text("Dec 10", { detail: "Alice" })),
    ],
    lists: [
      list("blocks", "Blocks", [
        entry(3, "Patch the attic ceiling", STATUS.waiting),
      ]),
    ],
    history_count: 2,
    form: itemForm({
      type: "decision",
      title: "Which shingles go on the roof?",
      pick: "one",
      decided_by: "both",
    }),
    pick: { value: "one", label: "One" },
    options: [
      // An open option, or one with answers, has no status words.
      option(
        IDS.optionA,
        "Architectural shingles",
        {},
        {
          fallback: true,
          work_words: "2 tasks",
        },
      ),
      option(IDS.optionB, "Standing-seam metal", {}),
      option(
        IDS.optionC,
        "Cedar shakes",
        {},
        {
          actions: answers(IDS.optionC),
        },
      ),
    ],
    tree: {
      nodes: [
        node(
          IDS.decision,
          "Which shingles go on the roof?",
          "decision",
          IDS.project,
          STATUS.toDecide,
        ),
        node(
          IDS.optionA,
          "Architectural shingles",
          "option",
          IDS.decision,
          STATUS.open,
        ),
        node(
          step(2),
          "Order the shingles",
          "task",
          IDS.optionA,
          STATUS.waiting,
        ),
        node(
          step(5),
          "Book the dumpster",
          "task",
          IDS.optionA,
          STATUS.done,
          true,
        ),
        node(
          IDS.optionB,
          "Standing-seam metal",
          "option",
          IDS.decision,
          STATUS.open,
        ),
        node(
          IDS.optionC,
          "Cedar shakes",
          "option",
          IDS.decision,
          STATUS.proposed,
        ),
      ],
    },
    ...over,
  };
}

/** A project with eight steps, three done, and the firms and places it touches. */
export function projectRecord(
  over: Partial<RecordResponse> = {},
): RecordResponse {
  const steps = [
    entry(1, "Pick the shingle color", STATUS.done, true),
    entry(6, "Get three quotes", STATUS.done, true),
    entry(7, "Choose the roofer", STATUS.done, true),
    {
      ...entry(
        0,
        "Which shingles go on the roof?",
        STATUS.toDecide,
        false,
        "decision",
      ),
      link: link.decision,
    },
    {
      ...entry(0, "Book a start date", STATUS.late),
      link: link.task,
    },
    entry(2, "Order the shingles", STATUS.waiting),
    entry(3, "Patch the attic ceiling", STATUS.waiting),
  ];
  return {
    ...base,
    id: IDS.project,
    kind: "projects",
    type: "project",
    title: "Roof",
    crumbs: [],
    status: STATUS.underway,
    actions: [
      {
        key: "add_step",
        label: "Add step",
        primary: true,
        defaults: { parent_id: IDS.project, type: "task" },
      },
      {
        key: "add_decision",
        label: "Add decision",
        defaults: { parent_id: IDS.project, type: "decision" },
      },
      { key: "change", label: "Change" },
      { key: "dates", label: "Dates" },
      { key: "links", label: "Comes after and places" },
    ],
    fields: [
      field("owner", "Who", text("Bob", { avatar: bob })),
      field("phase", "Phase", text("Before move-in", { link: link.phase })),
      field("priority", "Priority", text("Must")),
      field("target", "Due", text("Feb 20")),
      field("progress", "Progress", {
        progress: { done: 1, total: 7, percent: 14, words: "1/7" },
      }),
      field("next", "Next", text("Book a start date", { link: link.task })),
      field("forecast", "Forecast", text("Mar 4", { tone: "warning" })),
      // Health is a field, not a flag.
      field("health", "Health", {
        text: "At risk",
        value: "at_risk",
        tone: "warning",
        title: "At risk: the target is Feb 20",
      }),
      field("changed", "Changed", text("Dec 12", { detail: "Bob" })),
    ],
    notes: "Insurance covers the flashing, not the shingles.",
    lists: [
      list("steps", "Steps", steps, {
        more: {
          label: "See all",
          list: "tasks",
          query: { project: IDS.project },
        },
      }),
      list("parties", "People and firms", [
        {
          link: link.firm,
          title: "Summit Roofing",
          type: "party",
          done: false,
          status: text("Roofer", { tone: "muted" }),
          avatar: firm,
        },
        {
          link: link.painter,
          title: "Larkspur Painting",
          type: "party",
          done: false,
          status: text("Painter", { tone: "muted" }),
          avatar: { initials: "LP", tone: "firm" },
        },
      ]),
      list("places", "Places", PLACES),
    ],
    history_count: 12,
    form: itemForm({
      type: "project",
      parent_id: null,
      title: "Roof",
      owner_person_id: IDS.bob,
      priority: "must",
    }),
    ...over,
  };
}

/** A roofing firm: what it does and what Alice and Bob wait on it for, per project. */
export function partyRecord(
  over: Partial<RecordResponse> = {},
): RecordResponse {
  return {
    ...base,
    id: IDS.firm,
    kind: "parties",
    type: "party",
    title: "Summit Roofing",
    crumbs: [],
    status: null,
    avatar: firm,
    actions: [
      { key: "change", label: "Change", primary: true },
      {
        key: "add_task",
        label: "Add task",
        defaults: { doer_party_id: IDS.firm },
      },
    ],
    fields: [
      field("kind", "Kind", text("Firm")),
      field("trade", "Trade", text("Roofer")),
      field("other_names", "Other names", text("Ridgeline")),
      field(
        "reach_by",
        "Reach by",
        text("Larkspur Painting", { link: link.painter }),
      ),
      field("license", "License", text("RC-20418")),
    ],
    lists: [
      list(IDS.project, "Roof", [
        {
          ...entry(0, "Book a start date", STATUS.late),
          link: link.task,
        },
        entry(2, "Order the shingles", STATUS.waiting),
      ]),
      list(IDS.kitchen, "Kitchen", [
        entry(8, "Vent the range hood through the roof", STATUS.ready),
      ]),
    ],
    history_count: 3,
    form: {
      form_kind: "party",
      id: IDS.firm,
      name: "Summit Roofing",
      kind: "firm",
      other_names: ["Ridgeline"],
      member_of_id: null,
      reach_by_id: IDS.painter,
      trade: "Roofer",
      license: "RC-20418",
      referred_by_id: null,
      person_id: null,
    },
    ...over,
  };
}

/** A place in the house, with the place inside it and the work there per project. */
export function placeRecord(
  over: Partial<RecordResponse> = {},
): RecordResponse {
  return {
    ...base,
    id: IDS.place,
    kind: "places",
    type: "place",
    title: "Roof",
    crumbs: [{ words: "House", link: link.house }],
    status: null,
    avatar: { initials: "R", tone: "place" },
    actions: [
      { key: "change", label: "Change", primary: true },
      {
        key: "add_place",
        label: "Add place",
        defaults: { part_of_id: IDS.place },
      },
    ],
    fields: [
      field("part_of", "Part of", text("House", { link: link.house })),
      field("other_names", "Other names", {}),
      field("area", "Area", text("Exterior")),
    ],
    lists: [
      list("inside", "Inside it", [
        {
          link: link.attic,
          title: "Attic",
          type: "place",
          done: false,
          status: null,
          avatar: { initials: "A", tone: "firm" },
        },
      ]),
      list(IDS.project, "Roof", [
        {
          ...entry(0, "Book a start date", STATUS.late),
          link: link.task,
        },
        entry(2, "Order the shingles", STATUS.waiting),
      ]),
    ],
    history_count: 1,
    form: {
      form_kind: "place",
      id: IDS.place,
      name: "Roof",
      other_names: [],
      part_of_id: IDS.house,
      area_key: "exterior",
    },
    ...over,
  };
}

/** The current phase, with its projects. */
export function phaseRecord(
  over: Partial<RecordResponse> = {},
): RecordResponse {
  return {
    ...base,
    id: IDS.phase,
    kind: "phases",
    type: "phase",
    title: "Before move-in",
    crumbs: [],
    status: text("Now", { tone: "primary" }),
    color: "chart-1",
    actions: [],
    fields: [
      field("starts_on", "Starts", text("Nov 1")),
      field("ends_on", "Ends", text("Feb 28")),
      field("progress", "Progress", {
        progress: { done: 5, total: 21, percent: 23.8, words: "5/21" },
      }),
    ],
    lists: [
      list("projects", "Projects", [
        {
          link: link.project,
          title: "Roof",
          type: "project",
          done: false,
          status: STATUS.underway,
          avatar: null,
        },
        {
          link: link.kitchen,
          title: "Kitchen",
          type: "project",
          done: false,
          status: STATUS.notStarted,
          avatar: null,
        },
      ]),
    ],
    history_count: 0,
    form: null,
    ...over,
  };
}

/** Every builder by link kind. */
export const RECORD_BUILDERS = {
  task: taskRecord,
  decision: decisionRecord,
  project: projectRecord,
  party: partyRecord,
  place: placeRecord,
  phase: phaseRecord,
} as const;

const change = (n: number, at: string): ChangeResponse => ({
  id: step(n),
  at,
  actor_kind: "person",
  person_id: IDS.bob,
  for_person_id: null,
  token_name: null,
  role: null,
  agent_label: null,
  channel: "web",
  record_kind: "item",
  record_id: IDS.task,
  field: "status",
  value_read: null,
  old_value: null,
  new_value: null,
  why: "",
  source: null,
  state: "applied",
  reverses_change_id: null,
  settled_by_person_id: null,
  settled_at: null,
  settled_outcome: null,
});

/** A record's history read. */
export function historyRead(): HistoryResponse {
  return {
    entries: [
      {
        at: "2026-12-12T15:04:00Z",
        day: "Dec 12",
        headline: "Status set to Waiting",
        details: ["Was Ready"],
        why: "Ridgeline asked for photos first.",
        by: "Bob",
        state: null,
        changes: [change(80, "2026-12-12T15:04:00Z")],
      },
      {
        at: "2026-12-02T09:30:00Z",
        day: "Dec 2",
        headline: "Asked Summit Roofing",
        details: [],
        why: null,
        by: "Alice",
        state: null,
        changes: [change(81, "2026-12-02T09:30:00Z")],
      },
    ],
    agents_note: null,
  };
}

/** The pickers read, for the dialogs' lists. */
export function pickersRead(): PickersResponse {
  return {
    people: [choice(IDS.alice, "Alice"), choice(IDS.bob, "Bob")],
    parties: [
      choice(IDS.painter, "Larkspur Painting", "Painter"),
      choice(IDS.firm, "Summit Roofing", "Roofer"),
    ],
    places: [
      choice(IDS.attic, "Attic", "Roof"),
      choice(IDS.house, "House"),
      choice(IDS.place, "Roof", "House"),
    ],
    projects: [choice(IDS.kitchen, "Kitchen"), choice(IDS.project, "Roof")],
    phases: [],
    priorities: [],
    items: [
      choice(IDS.project, "Roof", null, "project"),
      choice(
        IDS.decision,
        "Which shingles go on the roof?",
        "Roof",
        "decision",
      ),
      choice(IDS.task, "Book a start date", "Roof", "task"),
      choice(step(2), "Order the shingles", "Roof", "task"),
    ],
    placements: [],
  };
}

/** The longest title the house has. */
export const LONG_TITLE =
  "Ask Summit Roofing whether the north-side flashing, the chimney cricket and the gutter apron can all go in on the same visit";

/** The longest notes the house has: a paragraph per line, a label, an unbroken link. */
export const LONG_NOTES = [
  "Larkspur Glazing measured all nine openings on Nov 28. The two bedroom windows on the north side are a half inch out of square, so they need custom frames rather than the stock size the quote assumed.",
  "Alice asked for low-E glass on the west side only, where the afternoon sun hits the living room. The east windows keep the clear glass, which saves a little and matches the kitchen.",
  "The crew needs the blinds down and the sills cleared the day before. Bob will move the plants from the bay window to the porch and cover the floor along the walls with the old drop cloths from the garage.",
  "Permit: the city wants the egress sizes on the form for both bedrooms. The form is at https://permits.example.org/residential/window-replacement/egress-worksheet-and-checklist?type=bedroom&step=measurements and takes about ten minutes.",
  "The old frames go to the salvage yard on Mill Road if the crew has room in the truck; otherwise they leave them by the shed and we book the bulky pickup for the week after.",
  "Done when: all nine windows are in, the trim is caulked and painted, the permit is signed off, and the movers can come on the first without stepping around ladders.",
  "Open question: whether the bathroom window gets frosted glass now or later. Larkspur can do it in the same visit for a small fee, but the order has to go in with the rest.",
].join("\n");
