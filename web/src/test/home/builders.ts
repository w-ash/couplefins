/**
 * Fixture builders for Home's reads, shared by Vitest and the dev fixture route. Every
 * value is invented: Alice, Bob, and firms of the invented house. Today is Dec 17.
 */
import type {
  ActionOut,
  AddOut,
  CellKind,
  CellOut,
  Color,
  ColumnOut,
  FilterOut,
  GroupOut,
  ItemStatus,
  ListResponse,
  NeedsYouResponse,
  OrderGroupBody,
  PageCountOut,
  PlacementOut,
  Priority,
  ProgressOut,
  ReorderRequest,
  RowOut,
  SectionOut,
  SortOut,
  Tone,
  ViewOut,
} from "@/api/generated/model";
import {
  addItem,
  addPlace,
  avatarOf,
  BARE,
  dayOfWords,
  decidesCell,
  doerCell,
  dueCell,
  firmDueCell,
  IDS,
  type ItemValues,
  idOf,
  ownerCell,
  type PartyValues,
  PHASES,
  type PlaceValues,
  partyCells,
  partyId,
  partyName,
  phaseCell,
  phaseId,
  placeCells,
  placeId,
  priorityCell,
  projectCell,
  projectId,
  recordId,
  STATES,
  statusCell,
  stepAdds,
  targetCell,
  type Who,
} from "./items";
import { doneToggle } from "./record-builders";

/** Rows per page of a list read. */
export const PAGE_SIZE = 100;

function whoCell(who: Who | null | undefined): CellOut | undefined {
  if (who === undefined) return undefined;
  if (who === null) return { text: "Nobody yet", tone: "muted" };
  return { text: who, avatar: avatarOf(who) };
}

/** What a task waits on: the step it comes after, or a party and the day it was asked. */
type Waits = { after: string } | { party: string; asked?: string };

/**
 * The Waits on cell as the server words it, with no tone: the step alone (the status
 * says "Blocked"), else the party and "asked Dec 2", or "Asked Dec 2" alone when
 * the party is the row's Who.
 */
function waitsCell(
  waits: Waits | undefined,
  who: Who | null | undefined,
): CellOut | undefined {
  if (!waits) return undefined;
  if ("after" in waits) return { text: waits.after };
  if (waits.asked && waits.party === who) {
    return { text: `Asked ${waits.asked}` };
  }
  return {
    text: waits.party,
    avatar: avatarOf(waits.party),
    ...(waits.asked ? { detail: `asked ${waits.asked}` } : {}),
  };
}

/** A cell's words, or words with a tone and a detail. */
type Words = string | { text: string; tone?: Tone; detail?: string };

function cell(words: Words | undefined): CellOut | undefined {
  if (words === undefined) return undefined;
  return typeof words === "string" ? { text: words } : { ...words };
}

function column(
  key: string,
  label: string,
  kind: CellKind,
  width: number | null,
  min: number,
  drop: number | null,
  more: Partial<ColumnOut> = {},
): ColumnOut {
  return {
    key,
    label,
    kind,
    width,
    min_width: min,
    align: "start",
    hidden: false,
    sortable: false,
    drop_rank: drop,
    grouped: false,
    ...more,
  };
}

/** The read's columns, sortable by its sorts and grouped by its grouping's constant ones. */
function finish(
  columns: ColumnOut[],
  sorts: SortOut[],
  grouped: string[],
): ColumnOut[] {
  return columns.map((c) => ({
    ...c,
    sortable: sorts.some((s) => s.key === c.key),
    grouped: grouped.includes(c.key),
  }));
}

const asc = (key: string, label: string): SortOut => ({
  key,
  label,
  direction: "ascending",
});
const desc = (key: string, label: string): SortOut => ({
  key,
  label,
  direction: "descending",
});

// -- The invented house --

const NOW_PHASE = "Move-in";

export interface TaskSpec {
  /** An id the task keeps wherever it goes; by default, its place's. */
  id?: string;
  title: string;
  status: [string, Tone];
  /** A name, a firm, or null for no doer. */
  who?: Who | null;
  due?: Words;
  waits?: Waits;
  place?: string;
  project: string;
  /** The By date bucket. */
  bucket?: string;
  type?: "task" | "decision";
  done?: boolean;
  /** A date someone outside set. */
  firmDue?: string;
}

const READY: [string, Tone] = ["Ready", "primary"];
const LATE: [string, Tone] = ["Late", "destructive"];
const WAITING: [string, Tone] = ["Waiting", "warning"];
const AFTER: [string, Tone] = ["Blocked", "muted"];
const UNDERWAY: [string, Tone] = ["Underway", "primary"];
const ON_HOLD: [string, Tone] = ["On hold", "muted"];
const DONE: [string, Tone] = ["Done", "muted"];
const late = (text: string): Words => ({ text, tone: "destructive" });

/** The open tasks of the invented house, in the server's order. */
export const HOUSE_TASKS: TaskSpec[] = [
  {
    project: "Roof",
    title: "Book a start date",
    firmDue: "Jan 5",
    status: LATE,
    who: "Summit Roofing",
    due: late("Dec 9"),
    waits: { party: "Summit Roofing", asked: "Dec 2" },
    place: "Roof",
    bucket: "late",
  },
  {
    project: "Roof",
    title: "Tear off and replace",
    status: AFTER,
    who: "Summit Roofing",
    due: "Feb 6",
    waits: { after: "Book a start date" },
    place: "Roof",
    bucket: "month_2",
  },
  {
    project: "Roof",
    title: "Get three roof quotes",
    status: DONE,
    who: "Bob",
    done: true,
    place: "Roof",
    bucket: "no_date",
  },
  {
    project: "Roof",
    title: "Insulate the attic while the roof is open",
    status: ["Proposed", "muted"],
    who: "Bob",
    place: "Attic",
    bucket: "no_date",
  },
  {
    project: "Roof",
    title: "Clear the gutters before the crew arrives",
    status: READY,
    who: "Alice",
    due: "Dec 19",
    place: "Roof",
    bucket: "this_week",
  },
  {
    project: "Roof",
    title: "Move the car out of the driveway",
    status: READY,
    who: "Bob",
    due: "Feb 5",
    place: "Driveway",
    bucket: "month_2",
  },
  {
    project: "Roof",
    title: "Photograph the attic before work starts",
    status: READY,
    who: "Alice",
    due: "Jan 30",
    place: "Attic",
    bucket: "month_1",
  },
  {
    project: "Move in",
    title: "Pack the books and the kitchen",
    status: READY,
    who: "Alice",
    due: "Feb 15",
    bucket: "month_2",
  },
  {
    project: "Move in",
    title: "Book movers",
    status: READY,
    who: "Two Rivers Moving",
    due: { text: "Feb 20", detail: "booked" },
    bucket: "month_2",
  },
  {
    project: "Move in",
    title: "Change the address with the bank",
    status: READY,
    who: "Bob",
    due: "Jan 10",
    bucket: "month_1",
  },
  {
    project: "Move in",
    title: "Set up internet at the new place",
    status: WAITING,
    who: "Bob",
    due: "Jan 8",
    waits: { party: "Brightline Internet", asked: "Dec 12" },
    bucket: "month_1",
  },
  {
    project: "Move in",
    title: "Return the old keys",
    firmDue: "Feb 28",
    status: READY,
    who: "Alice",
    due: "Feb 28",
    bucket: "later",
  },
  {
    project: "Move in",
    title: "Label every box by room",
    status: UNDERWAY,
    who: "Both of us",
    due: "Feb 14",
    bucket: "month_2",
  },
  {
    project: "Kitchen",
    title: "Fix the drip under the kitchen sink",
    status: WAITING,
    who: "Pine Street Plumbing",
    waits: { party: "Pine Street Plumbing", asked: "Dec 15" },
    place: "Kitchen",
    bucket: "no_date",
  },
  {
    project: "Kitchen",
    title: "Measure for the new counters",
    status: READY,
    who: "Alice",
    due: "Dec 22",
    place: "Kitchen",
    bucket: "next_week",
  },
  {
    project: "Kitchen",
    title: "Order cabinet handles",
    status: READY,
    who: "Bob",
    due: "Jan 4",
    place: "Kitchen",
    bucket: "rest_of_month",
  },
  {
    project: "Kitchen",
    title: "Patch the wall behind the stove",
    status: AFTER,
    who: "Alice",
    waits: { after: "Measure for the new counters" },
    place: "Kitchen",
    bucket: "no_date",
  },
  {
    project: "Kitchen",
    title: "Pick a backsplash tile",
    status: READY,
    who: "Both of us",
    due: "Jan 12",
    place: "Kitchen",
    bucket: "month_1",
  },
  {
    project: "Kitchen",
    title: "Replace the range hood filter",
    status: ON_HOLD,
    who: "Bob",
    place: "Kitchen",
    bucket: "no_date",
  },
  {
    project: "Insurance fixes",
    title:
      "Ask the city whether the back-steps handrail needs its own permit or can ride on the roof permit",
    status: WAITING,
    who: "Alice",
    waits: { party: "City building office", asked: "Dec 10" },
    place: "Back steps",
    bucket: "no_date",
  },
  {
    project: "Insurance fixes",
    title: "Send photos of every fix to the insurer",
    status: AFTER,
    who: "Alice",
    due: "Jan 8",
    waits: { after: "Get the insurer's list of fixes" },
    bucket: "month_1",
  },
  {
    project: "Insurance fixes",
    title: "Get the insurer's list of fixes",
    firmDue: "Dec 31",
    status: LATE,
    who: "Harbor Mutual",
    due: late("Dec 12"),
    waits: { party: "Harbor Mutual", asked: "Dec 1" },
    bucket: "late",
  },
  {
    project: "Insurance fixes",
    title: "Replace the smoke detectors",
    status: READY,
    who: "Bob",
    due: "Dec 20",
    place: "Hallway",
    bucket: "this_week",
  },
  {
    project: "Insurance fixes",
    title: "Secure the loose railing",
    status: READY,
    who: "Oak Fence Co",
    due: "Dec 23",
    place: "Back steps",
    bucket: "next_week",
  },
  {
    project: "Insurance fixes",
    title: "Service the furnace",
    status: READY,
    who: "Warmway Heating",
    due: "Jan 6",
    place: "Basement",
    bucket: "month_1",
  },
  {
    project: "Dry out the basement",
    title: "Regrade the soil by the back corner",
    status: READY,
    who: null,
    place: "Yard",
    bucket: "no_date",
  },
  {
    project: "Dry out the basement",
    title: "Seal the window wells",
    status: READY,
    who: "Bob",
    due: "Apr 20",
    place: "Basement",
    bucket: "later",
  },
  {
    project: "Dry out the basement",
    title: "Run a dehumidifier for a month",
    status: UNDERWAY,
    who: "Alice",
    place: "Basement",
    bucket: "no_date",
  },
  {
    project: "Dry out the basement",
    title: "Extend the downspouts",
    status: READY,
    who: null,
    place: "Yard",
    bucket: "no_date",
  },
  {
    project: "Back fence",
    title: "Get a fence quote",
    status: WAITING,
    who: "Oak Fence Co",
    waits: { party: "Oak Fence Co", asked: "Dec 5" },
    place: "Back fence",
    bucket: "no_date",
  },
  {
    project: "Back fence",
    title: "Mark the property line",
    status: READY,
    who: "Bob",
    due: "Mar 2",
    place: "Yard",
    bucket: "later",
  },
  {
    project: "Back fence",
    title: "Talk to the neighbors about the shared post",
    status: READY,
    who: "Alice",
    place: "Back fence",
    bucket: "no_date",
  },
];

const BUCKETS: {
  key: string;
  label: string;
  color: Color;
  meta: string;
  folded?: boolean;
}[] = [
  { key: "late", label: "Late", color: "destructive", meta: "" },
  {
    key: "this_week",
    label: "This week",
    color: "neutral",
    meta: "Dec 17 – Dec 20",
  },
  {
    key: "next_week",
    label: "Next week",
    color: "neutral",
    meta: "Dec 21 – Dec 27",
  },
  {
    key: "rest_of_month",
    label: "Later in December",
    color: "neutral",
    meta: "Dec 28 – Dec 31",
  },
  {
    key: "month_1",
    label: "January",
    color: "neutral",
    meta: "Jan 1 – Jan 31",
  },
  {
    key: "month_2",
    label: "February",
    color: "neutral",
    meta: "Feb 1 – Feb 28",
  },
  { key: "later", label: "Later", color: "neutral", meta: "", folded: true },
  {
    key: "no_date",
    label: "No date",
    color: "neutral",
    meta: "",
    folded: true,
  },
];

/** Invented project names for long reads, each in a phase of the house. */
const MORE_PROJECTS = [
  "Garage door",
  "Garden beds",
  "Paint the bedrooms",
  "Bathroom refresh",
  "Windows",
  "Solar",
  "Attic stairs",
  "Driveway",
  "Porch light",
  "Laundry room",
  "Mudroom hooks",
  "Shed",
  "Hallway floor",
  "Office shelves",
  "Guest room",
  "Front walk",
  "Mailbox",
  "Water heater",
  "Gutters",
  "Chimney",
  "Deck stain",
  "Closet doors",
  "Pantry",
  "Back steps",
];

// -- Ids, as the server keys groups and filter values --

const numbered = (at: number) => `task-${String(at + 1).padStart(4, "0")}`;

/** The order's groups, as the server sends them. */
const stepGroup = (project: string): OrderGroupBody => ({
  kind: "step",
  parent_id: projectId(project),
});
const projectGroup = (
  phase: string | null,
  priority: Priority | null,
): OrderGroupBody => ({
  kind: "project",
  phase_id: phase && phaseId(phase),
  priority,
});
/** The priorities in order, then none, with their words. */
const PRIORITIES: [Priority | null, string][] = [
  ["must", "Must"],
  ["should", "Should"],
  ["could", "Could"],
  ["wont", "Won't"],
  [null, "No priority"],
];
/** The words of a priority. */
const priorityWords = (priority: Priority | null) =>
  PRIORITIES.find(([key]) => key === priority)?.[1] ?? "";
/** A phase and priority group's key. */
const priorityKey = (phase: string | null, priority: Priority | null) =>
  `${phase ? phaseId(phase) : "none"}/${priority ?? "none"}`;

/** Each row with its place in its order group, and whether it drags as the list reads. */
function ordered(rows: RowOut[], drags: boolean): RowOut[] {
  const next = new Map<string, number>();
  return rows.map((row) => {
    if (!row.reorder_group) return row;
    const key = JSON.stringify(row.reorder_group);
    const position = next.get(key) ?? 0;
    next.set(key, position + 1);
    return { ...row, position, can_drag: drags };
  });
}

/** A state's key, as the server keys its status groups and filter. */
const STATE_KEYS: Record<string, string> = {
  Ready: "ready",
  Late: "late",
  Waiting: "waiting",
  Blocked: "blocked",
  Underway: "underway",
  "On hold": "on_hold",
  Done: "done",
  Proposed: "proposed",
};
const stateKey = (words: string) => STATE_KEYS[words] ?? words.toLowerCase();

/** The server's order of task states, for its status groups and sort. */
const STATE_ORDER = [
  "late",
  "waiting",
  "underway",
  "ready",
  "blocked",
  "inactive",
  "on_hold",
  "proposed",
  "done",
  "dropped",
];

/** The stored status behind a state's words; every other state is an open task's. */
const STORED_STATUS: Record<string, ItemStatus> = {
  Done: "done",
  "On hold": "on_hold",
  Proposed: "proposed",
};

/**
 * The write of a row's mark, as the server sends it: an open task's to done, a done
 * task's back to open, and none for any other row.
 */
function toggleOf(
  id: string,
  type: RowOut["type"],
  status: ItemStatus,
): ActionOut | null {
  if (type !== "task" || (status !== "open" && status !== "done")) return null;
  return doneToggle(id, status);
}

/** A day's words ("Dec 9", "Jan 6") as a sortable day, Dec 17 being today; null for none. */
function dayOf(due: Words | undefined): number | null {
  const words = typeof due === "string" ? due : due?.text;
  if (!words) return null;
  const [month, day] = words.split(" ");
  const at = "JanFebMarAprMayJunJulAugSepOctNovDec".indexOf(month) / 3;
  // December is this year; the other months are next.
  return (at === 11 ? 0 : 12 + at) * 31 + Number.parseInt(day, 10);
}

// -- Rows --

/** A row's phone line, as the server words it: its cells' words, dotted. */
function metaOf(...cells: (CellOut | undefined)[]): string | null {
  return (
    cells
      .map((c) => c?.text)
      .filter(Boolean)
      .join(" · ") || null
  );
}

let ids = 0;
const nextId = (prefix: string) =>
  `${prefix}-${String(++ids).padStart(4, "0")}`;

/** The words of a cell, with the value and the picker that edit it. */
const edited = (
  words: CellOut | undefined,
  { value, picker }: CellOut,
): CellOut => ({ ...words, value, picker });

/** The stored values a task's or a project's words stand for. */
function valuesOf(spec: {
  status: [string, Tone];
  who?: Who | null;
  due?: Words;
  firmDue?: string;
}): ItemValues {
  const due = typeof spec.due === "string" ? { text: spec.due } : spec.due;
  const day = due ? dayOfWords(due.text) : null;
  const person = { Alice: IDS.alice, Bob: IDS.bob }[spec.who ?? ""] ?? null;
  return {
    ...BARE,
    status: STORED_STATUS[spec.status[0]] ?? "open",
    doer_party_id: spec.who ? partyId(spec.who) : null,
    owner_person_id: person,
    decided_by: spec.who === "Both of us" ? "both" : person,
    firm_due: spec.firmDue ? dayOfWords(spec.firmDue) : null,
    target: day,
    dates: day
      ? {
          [due?.detail === "booked" ? "booked" : "finish"]: {
            value: day,
            source: "Plan",
          },
        }
      : {},
  };
}

/** The cells of a row that show the item's stored values, as `values` change them. */
export function withValues(row: RowOut, values: Values): RowOut {
  if (row.type === "party") {
    return {
      ...row,
      cells: { ...row.cells, ...partyRow(partyOf(row, values)).cells },
    };
  }
  if (row.type === "place") {
    return {
      ...row,
      cells: { ...row.cells, ...placeRow(placeOf(row, values)).cells },
    };
  }
  const was = row.cells ?? {};
  const kind = row.type as "task" | "decision" | "project";
  const v: ItemValues = {
    ...BARE,
    status: (was.status?.value as ItemStatus) ?? "open",
    target: kind === "task" ? null : ((was.due?.value as string) ?? null),
    firm_due: (was.firm_due?.value as string) ?? null,
    ...values,
  };
  const due = Object.hasOwn(values, "dates") || Object.hasOwn(values, "target");
  const status = v.status;
  const state: [string, Tone] =
    STATES[status] ??
    (was.status?.value === status
      ? [was.status.text ?? "", was.status.tone ?? "muted"]
      : ["Ready", "primary"]);
  const cells: Record<string, CellOut> = {
    ...was,
    ...(values.title && { title: { ...was.title, text: values.title } }),
    ...(values.status && {
      check: { value: status },
      status: statusCell(kind, status, state, row.has_children),
    }),
    ...(Object.hasOwn(values, "doer_party_id") && {
      who: doerCell(v.doer_party_id),
    }),
    ...(Object.hasOwn(values, "decided_by") && {
      who: decidesCell(v.decided_by),
    }),
    ...(kind === "project" &&
      values.owner_person_id && { who: ownerCell(v, kind) }),
    ...(Object.hasOwn(values, "firm_due") && { firm_due: firmDueCell(v) }),
    ...(due && { due: kind === "task" ? dueCell(v) : targetCell(v) }),
  };
  return {
    ...row,
    done: status === "done",
    toggle: toggleOf(row.id, row.type, status),
    cells,
    meta: metaOf(cells.status, cells.who, cells.due),
  };
}

/** A task or decision row from its spec, keyed to its group. */
function taskRow(
  spec: TaskSpec,
  group: string,
  id = nextId(spec.type ?? "task"),
): RowOut {
  const project = projectOf(spec.project);
  const type = spec.type ?? "task";
  const v = valuesOf(spec);
  const { status } = v;
  const toggle = toggleOf(id, type, status);
  const cells: Record<string, CellOut | undefined> = {
    check: { value: status },
    title: { text: spec.title },
    status: statusCell(type, status, spec.status),
    who: edited(
      whoCell(spec.who),
      type === "task" ? doerCell(v.doer_party_id) : decidesCell(v.decided_by),
    ),
    due: edited(cell(spec.due), type === "task" ? dueCell(v) : targetCell(v)),
    waits: waitsCell(spec.waits, spec.who),
    place: cell(spec.place),
    project: projectCell(spec.project, spec.done),
    phase: { text: project.phase },
    owner: whoCell(project.who),
    firm_due: firmDueCell(v),
  };
  return {
    id,
    type,
    link: { kind: type, id },
    group_key: group,
    parent_id: projectId(spec.project),
    depth: 1,
    done: !!spec.done,
    toggle,
    // A settled step keeps its place.
    reorder_group: spec.done ? null : stepGroup(spec.project),
    cells: cellsOf(cells),
    meta: metaOf(cells.status, cells.who, cells.due),
  };
}

/**
 * A task's project by its title: one of the long reads', in a phase in turn, else the
 * house's own, whose title can go on.
 */
function projectOf(
  title: string,
): Pick<ProjectSpec, "phase" | "priority" | "who"> {
  const i = MORE_PROJECTS.indexOf(title);
  const own = HOUSE_PROJECTS.find((p) => `${p.title} `.startsWith(`${title} `));
  if (i < 0 && own) return own;
  const at = Math.max(0, i);
  const phases = ["Move-in", "After the refinance", "Year 1", "Later"] as const;
  return {
    phase: phases[at % 4],
    priority: PRIORITIES[at % 3][0],
    who: at % 2 ? "Bob" : "Alice",
  };
}

/** The phase color of a project, by its title. */
function projectColor(title: string): Color {
  return PHASES[projectOf(title).phase].color;
}

function group(
  key: string,
  label: string,
  count: number,
  more: Partial<GroupOut> = {},
): GroupOut {
  return {
    key,
    label,
    parent_key: null,
    count,
    color: "neutral",
    meta: null,
    progress: null,
    is_now: false,
    folded: false,
    adds: [],
    reorder_group: null,
    ...more,
  };
}

/** A filter's options, with how many rows hold each. */
function optionsOf(values: { value: string; label: string }[]) {
  const counts = new Map<
    string,
    { value: string; label: string; count: number }
  >();
  for (const v of values) {
    const was = counts.get(v.value);
    counts.set(v.value, { ...v, count: (was?.count ?? 0) + 1 });
  }
  return [...counts.values()];
}

function filter(
  key: string,
  label: string,
  values: { value: string; label: string }[],
  active: Record<string, string[]>,
): FilterOut {
  return { key, label, options: optionsOf(values), active: active[key] ?? [] };
}

/** What a list read may change from the builder's defaults. */
export interface ListOptions {
  view?: string;
  group?: string;
  sort?: string;
  q?: string | null;
  /** Active filter values by filter key. */
  filters?: Record<string, string[]>;
  /** Rows in all (tasks only): the house repeated across more projects. */
  size?: number;
  /** Pages loaded, 100 rows each; the rest wait behind `next_cursor`. */
  pages?: number;
  /** Rows in place of the built ones. */
  tasks?: TaskSpec[];
  /** Projects in place of the house's. */
  projects?: ProjectSpec[];
  decisions?: DecisionSpec[];
  parties?: PartySpec[];
  places?: PlaceSpec[];
  /** The record the read is narrowed to, by its id: a project's steps, a party's work. */
  scope?: { project?: string; party?: string; place?: string; phase?: string };
}

const TASK_VIEWS: ViewOut[] = [
  { key: "open", label: "Open", count: 32, sort: "order", group: "project" },
  { key: "mine", label: "Mine", count: 12, sort: "order", group: "project" },
  {
    key: "soon",
    label: "Next 14 days",
    count: 5,
    sort: "due",
    group: "project",
  },
  {
    key: "waiting",
    label: "Waiting on others",
    count: 6,
    sort: "asked",
    group: "waits",
  },
  { key: "by_date", label: "By date", count: 32, sort: "due", group: "date" },
  { key: "done", label: "Done", count: 6, sort: "closed", group: "none" },
];

const TASK_SORTS: SortOut[] = [
  asc("order", "Order"),
  asc("title", "Task"),
  asc("due", "Due"),
  asc("asked", "Asked"),
  asc("status", "Status"),
  asc("who", "Who"),
  desc("changed", "Changed"),
];

const TASK_GROUP_BYS = [
  { key: "project", label: "Project" },
  { key: "phase", label: "Phase" },
  { key: "status", label: "Status" },
  { key: "who", label: "Who" },
  { key: "waits", label: "Waits on" },
  { key: "none", label: "None" },
];

/** The columns each grouping makes the same in every group. */
const TASK_GROUPED: Record<string, string[]> = {
  project: ["project", "phase"],
  steps: ["project", "phase"],
  phase: ["phase"],
  status: ["status"],
  who: ["who"],
  waits: ["waits"],
};

/** The party a task waits on, if it waits on one. */
const waitedOn = (spec: TaskSpec) =>
  spec.waits && "party" in spec.waits ? spec.waits : null;

/** Each sort's value of a task; a sort with none keeps the server's order. */
const TASK_SORT_VALUES: Record<
  string,
  (spec: TaskSpec) => string | number | null
> = {
  title: (spec) => spec.title.toLowerCase(),
  due: (spec) => dayOf(spec.due),
  asked: (spec) => dayOf(waitedOn(spec)?.asked),
  status: (spec) => STATE_ORDER.indexOf(stateKey(spec.status[0])),
  who: (spec) => spec.who?.toLowerCase() ?? null,
};

/** The specs by a sort's value, those with none last, ties in the order given. */
function sortedBy<T>(
  items: T[],
  value: ((item: T) => string | number | null) | undefined,
): T[] {
  if (!value) return items;
  const has = items.filter((i) => value(i) !== null);
  has.sort((a, b) => {
    const [x, y] = [value(a) ?? 0, value(b) ?? 0];
    return x < y ? -1 : x > y ? 1 : 0;
  });
  return [...has, ...items.filter((i) => value(i) === null)];
}

/** A task's group key under a grouping: an id, a state, a date bucket, or "none". */
function taskGroupKey(groupBy: string, spec: TaskSpec): string {
  switch (groupBy) {
    case "date":
      return spec.bucket ?? "no_date";
    case "status":
      return stateKey(spec.status[0]);
    case "phase":
      return phaseId(projectOf(spec.project).phase);
    case "who":
      return spec.who ? partyId(spec.who) : "none";
    case "waits": {
      const party = waitedOn(spec)?.party;
      return party ? partyId(party) : "none";
    }
    case "none":
      return "none";
    case "steps":
      return spec.done ? "done" : projectId(spec.project);
    default:
      return projectId(spec.project);
  }
}

/** A group's color from a state's tone, as the server maps it. */
const TONE_COLORS: Record<Tone, Color> = {
  primary: "primary",
  warning: "warning",
  destructive: "destructive",
  muted: "neutral",
};

/** One group per party the tasks name, by name, then the tasks with none. */
function partyGroups(
  specs: TaskSpec[],
  partyOf: (spec: TaskSpec) => string | null | undefined,
  count: (key: string) => number,
  more: (name: string, specs: TaskSpec[]) => Partial<GroupOut>,
  none: string,
): GroupOut[] {
  const names = [
    ...new Set(specs.map(partyOf).filter((n): n is string => !!n)),
  ].sort((a, b) => a.toLowerCase().localeCompare(b.toLowerCase()));
  const groups = names.map((name) =>
    group(partyId(name), name, count(partyId(name)), {
      color: "neutral",
      ...more(
        name,
        specs.filter((s) => partyOf(s) === name),
      ),
    }),
  );
  return count("none")
    ? [...groups, group("none", none, count("none"))]
    : groups;
}

/** Projects by phase, then priority, as every list orders them. */
function byProjectOrder<T>(
  items: T[],
  projectFor: (item: T) => Pick<ProjectSpec, "phase" | "priority">,
): T[] {
  const keys = Object.keys(PHASES).flatMap((name) =>
    PRIORITIES.map(([priority]) => priorityKey(name, priority)),
  );
  const rank = (item: T) => {
    const { phase, priority } = projectFor(item);
    return keys.indexOf(priorityKey(phase, priority));
  };
  return [...items].sort((a, b) => rank(a) - rank(b));
}

/** How a list says it is grouped another way than its view. */
const groupedWords = (label: string) =>
  label === "None" ? "Not grouped" : `Grouped by ${label}`;

/** The groups of a Tasks read under a grouping, in the server's order. */
function taskGroups(
  groupBy: string,
  specs: TaskSpec[],
  /** The values that put a new task in the list, or null where it adds none. */
  within: Record<string, string> | null,
  adds: AddOut[],
): GroupOut[] {
  const count = (key: string) =>
    specs.filter((s) => taskGroupKey(groupBy, s) === key).length;
  switch (groupBy) {
    case "date":
      return BUCKETS.filter((b) => count(b.key) > 0).map((b) =>
        group(b.key, b.label, count(b.key), {
          color: b.color,
          meta: b.meta || null,
          folded: !!b.folded,
        }),
      );
    case "phase":
      return Object.entries(PHASES).map(([name, phase]) =>
        group(phaseId(name), name, count(phaseId(name)), {
          color: phase.color,
          meta: phase.dates || null,
          is_now: name === NOW_PHASE,
        }),
      );
    case "status":
      return STATE_ORDER.flatMap((key) => {
        const spec = specs.find((s) => stateKey(s.status[0]) === key);
        if (!spec) return [];
        const [words, tone] = spec.status;
        return [
          group(key, words, count(key), {
            color: TONE_COLORS[tone],
            folded: key === "done",
          }),
        ];
      });
    case "who":
      return partyGroups(
        specs,
        (s) => s.who,
        count,
        (name) => ({
          adds: within
            ? [
                addItem(
                  "task",
                  { ...within, doer_party_id: partyId(name) },
                  name,
                ),
              ]
            : [],
        }),
        "Nobody yet",
      );
    case "waits":
      return partyGroups(
        specs,
        (s) => waitedOn(s)?.party,
        count,
        (_name, mine) => {
          const asked = sortedBy(
            mine.map((s) => waitedOn(s)?.asked),
            dayOf,
          )[0];
          return { color: "warning", meta: asked ? `asked ${asked}` : null };
        },
        "Waits on no one",
      );
    case "none":
      return [group("none", "Tasks", specs.length, { adds })];
    case "steps": {
      // The project's open steps in an Open group, with its Add row, then Done folded.
      const title = specs[0]?.project ?? "";
      const key = projectId(title);
      return [
        group(key, "Open", count(key), {
          color: projectColor(title),
          adds: stepAdds(key),
          reorder_group: stepGroup(title),
        }),
        ...(count("done")
          ? [group("done", "Done", count("done"), { folded: true })]
          : []),
      ];
    }
    default:
      return byProjectOrder(projectsIn(specs), projectOf).map((title) => {
        const key = projectId(title);
        const project = projectOf(title);
        const late = specs.filter(
          (s) => s.project === title && s.status === LATE,
        ).length;
        return group(key, title, count(key), {
          color: projectColor(title),
          meta:
            [
              project.phase,
              priorityWords(project.priority),
              late ? `${late} late` : null,
            ]
              .filter(Boolean)
              .join(" · ") || null,
          adds: within ? [addItem("task", { ...within, parent_id: key })] : [],
          reorder_group: stepGroup(title),
        });
      });
  }
}

/** The titles of the tasks' projects, once each. */
const projectsIn = (specs: TaskSpec[]) => [
  ...new Set(specs.map((s) => s.project)),
];

/** The tasks for a size: the house's own, then the same work under more projects. */
function houseTasks(size: number | undefined): TaskSpec[] {
  if (!size) return HOUSE_TASKS;
  const names = [...projectsIn(HOUSE_TASKS), ...MORE_PROJECTS];
  const perGroup = 10;
  return Array.from({ length: size }, (_, i) => {
    const base = HOUSE_TASKS[i % HOUSE_TASKS.length];
    return {
      ...base,
      project: names[Math.floor(i / perGroup) % names.length],
    };
  });
}

/** A project's steps: one view, its open steps in Order, then its done ones. */
const STEPS_VIEW: ViewOut = {
  key: "steps",
  label: "Steps",
  count: null,
  sort: "order",
  group: "steps",
};

/** The house's tasks the scope narrows to: a project's, a party's or a place's. */
function scoped(specs: TaskSpec[], scope: ListOptions["scope"]): TaskSpec[] {
  if (scope?.project) {
    return specs.filter((t) => projectId(t.project) === scope.project);
  }
  if (scope?.party) {
    return specs.filter((t) => t.who && partyId(t.who) === scope.party);
  }
  if (scope?.place) {
    return specs.filter((t) => t.place && placeId(t.place) === scope.place);
  }
  return specs;
}

/** A Tasks read of the invented house: grouped by project unless `group` says otherwise. */
function tasksRead(options: ListOptions): ListResponse {
  const steps = !!options.scope?.project;
  const views = steps ? [STEPS_VIEW] : TASK_VIEWS;
  const view = views.find((v) => v.key === options.view) ?? views[0];
  const groupBy = options.group ?? view.group;
  const sort = options.sort ?? view.sort;
  const specs = scoped(
    options.tasks ?? houseTasks(options.size),
    options.scope,
  );
  // By date sorts by its dates alone.
  const sorts =
    view.key === "by_date"
      ? TASK_SORTS.filter((s) => s.key === "due")
      : TASK_SORTS;

  const reorders = view.sort === "order" && view.group === views[0].group;
  const sortedWords =
    sort !== view.sort
      ? `Sorted by ${TASK_SORTS.find((s) => s.key === sort)?.label ?? sort}`
      : reorders && groupBy !== view.group
        ? groupedWords(
            TASK_GROUP_BYS.find((g) => g.key === groupBy)?.label ?? groupBy,
          )
        : null;

  const keyOf = (spec: TaskSpec) => taskGroupKey(groupBy, spec);
  const { project, party, place } = options.scope ?? {};
  const within = place
    ? null
    : {
        ...(project && { parent_id: project }),
        ...(party && { doer_party_id: party }),
      };
  const adds = project
    ? stepAdds(project)
    : within
      ? [addItem("task", within, partyName(party))]
      : [];
  const groups = taskGroups(groupBy, specs, within, adds);
  // Rows go in group order, as the server sends them, each group in the read's sort.
  const order = new Map(groups.map((g, i) => [g.key, i]));
  const all = sortedBy(
    specs.map((spec, i) => ({ spec, i })),
    (t) => TASK_SORT_VALUES[sort]?.(t.spec) ?? null,
  )
    .filter(({ spec }) => order.has(keyOf(spec)))
    .sort(
      (a, b) =>
        (order.get(keyOf(a.spec)) ?? 0) - (order.get(keyOf(b.spec)) ?? 0),
    )
    .map(({ spec, i }) => {
      // A long read repeats the house; only the house's own row is the record's.
      const own = i < HOUSE_TASKS.length;
      const id = own ? recordId(spec.title, numbered(i)) : numbered(i);
      return taskRow(spec, keyOf(spec), spec.id ?? id);
    });
  const rows = ordered(all, reorders && !sortedWords);
  const loaded = options.pages
    ? rows.slice(0, options.pages * PAGE_SIZE)
    : rows;
  const q = options.q ?? null;
  const active = options.filters ?? {};

  return {
    kind: "tasks",
    view: view.key,
    q,
    sort,
    group: groupBy,
    columns: finish(
      [
        column("check", "", "check", 36, 36, null),
        column("title", "Task", "title", null, 240, null),
        column("status", "Status", "status", 104, 96, null),
        column("who", "Who", "who", 176, 120, 5),
        column("due", "Due", "date", 128, 80, null),
        column("waits", "Waits on", "text", 240, 160, 3),
        column("place", "Place", "text", 116, 96, 2),
        column("project", "Project", "text", 150, 120, 4),
        column("phase", "Phase", "text", 110, 96, 1),
        column("firm_due", "Firm due", "date", 92, 80, 7, { hidden: true }),
        column("changed", "Changed", "date", 104, 92, 8, { hidden: true }),
        column("owner", "Owner", "who", 176, 120, 6, { hidden: true }),
      ],
      sorts,
      TASK_GROUPED[groupBy] ?? [],
    ),
    groups,
    rows: loaded,
    total: all.length,
    next_cursor: loaded.length < all.length ? String(loaded.length) : null,
    controls: {
      views: views.map((v) =>
        options.size && (v.key === "open" || v.key === "by_date")
          ? { ...v, count: all.length }
          : v,
      ),
      sorts,
      // By date has one grouping, its date buckets.
      group_bys:
        view.key === "by_date"
          ? [{ key: "date", label: "Date" }]
          : [
              ...(steps ? [{ key: "steps", label: "Steps" }] : []),
              ...TASK_GROUP_BYS,
            ],
      filters: [
        filter(
          "status",
          "Status",
          specs.map((t) => ({
            value: stateKey(t.status[0]),
            label: t.status[0],
          })),
          active,
        ),
        filter(
          "who",
          "Who",
          specs.map((t) =>
            t.who
              ? { value: partyId(t.who), label: t.who }
              : { value: "none", label: "Nobody yet" },
          ),
          active,
        ),
        filter(
          "project",
          "Project",
          specs.map((t) => ({ value: projectId(t.project), label: t.project })),
          active,
        ),
        filter(
          "phase",
          "Phase",
          specs.map((t) => {
            const phase = projectOf(t.project).phase;
            return { value: phaseId(phase), label: phase };
          }),
          active,
        ),
        filter(
          "place",
          "Place",
          specs.flatMap((t) =>
            t.place ? [{ value: placeId(t.place), label: t.place }] : [],
          ),
          active,
        ),
      ],
    },
    reorders,
    sorted_words: sortedWords,
    empty: {
      title:
        q || Object.keys(active).length
          ? "No matches"
          : steps
            ? "No steps"
            : "No open tasks",
      adds,
    },
  };
}

interface ProjectSpec {
  title: string;
  status: [string, Tone];
  health: [string, Tone];
  who: Who;
  due?: Words;
  waits?: Words;
  place?: string;
  priority: Priority | null;
  phase: keyof typeof PHASES;
  progress?: [done: number, total: number];
}

const ON_TRACK: [string, Tone] = ["On track", "primary"];
const AT_RISK: [string, Tone] = ["At risk", "warning"];
const UNKNOWN: [string, Tone] = ["Unknown", "muted"];
const NOT_STARTED: [string, Tone] = ["Not started", "muted"];

/** The open projects of the invented house, in the server's order. */
const HOUSE_PROJECTS: ProjectSpec[] = [
  {
    title: "Insurance fixes",
    status: UNDERWAY,
    health: ["Late", "destructive"],
    who: "Alice",
    due: late("Dec 15"),
    waits: "Get the insurer's list of fixes",
    place: "Back steps +2",
    priority: "must",
    phase: "Close",
    progress: [3, 8],
  },
  {
    title: "Closing paperwork",
    status: UNDERWAY,
    health: ON_TRACK,
    who: "Bob",
    due: "Nov 28",
    priority: "must",
    phase: "Close",
    progress: [5, 6],
  },
  {
    title: "Roof",
    status: UNDERWAY,
    health: AT_RISK,
    who: "Bob",
    due: "Feb 20",
    waits: "Book a start date",
    place: "Roof +1",
    priority: "must",
    phase: "Move-in",
    progress: [1, 7],
  },
  {
    title: "Move in",
    status: UNDERWAY,
    health: ON_TRACK,
    who: "Alice",
    due: "Feb 20",
    place: "Driveway",
    priority: "must",
    phase: "Move-in",
    progress: [1, 6],
  },
  {
    title: "Kitchen",
    status: UNDERWAY,
    health: ON_TRACK,
    who: "Alice",
    due: "Feb 27",
    waits: "Countertop",
    place: "Kitchen",
    priority: "should",
    phase: "Move-in",
    progress: [1, 6],
  },
  {
    title: "Utilities and accounts",
    status: NOT_STARTED,
    health: UNKNOWN,
    who: "Bob",
    due: "Jan 10",
    priority: "should",
    phase: "Move-in",
  },
  {
    title: "Paint the bedrooms",
    status: NOT_STARTED,
    health: UNKNOWN,
    who: "Both of us",
    due: "Jan 12",
    waits: "Bedroom colors",
    place: "Bedrooms",
    priority: "could",
    phase: "Move-in",
  },
  {
    title: "Windows",
    status: NOT_STARTED,
    health: UNKNOWN,
    who: "Bob",
    due: "Mar 15",
    place: "Bedrooms +3",
    priority: "should",
    phase: "After the refinance",
  },
  {
    title: "Back fence",
    status: ON_HOLD,
    health: UNKNOWN,
    who: "Alice",
    waits: "Oak Fence Co",
    place: "Back fence",
    priority: "could",
    phase: "After the refinance",
  },
  {
    title:
      "Dry out the basement and seal the window wells before the spring rains",
    status: NOT_STARTED,
    health: UNKNOWN,
    who: "Bob",
    place: "Basement",
    priority: "should",
    phase: "Year 1",
  },
  {
    title: "Solar",
    status: NOT_STARTED,
    health: UNKNOWN,
    who: "Alice",
    place: "Roof",
    priority: "could",
    phase: "Year 1",
  },
  {
    title: "Garden beds",
    status: NOT_STARTED,
    health: UNKNOWN,
    who: "Alice",
    place: "Yard",
    priority: "could",
    phase: "Year 1",
  },
];

const PROJECT_SORTS: SortOut[] = [
  asc("order", "Order"),
  asc("due", "Due"),
  desc("progress", "Progress"),
  asc("health", "Health"),
  asc("title", "Project"),
];

/** Each sort's value of a project; a sort with none keeps the server's order. */
const PROJECT_SORT_VALUES: Record<
  string,
  (spec: ProjectSpec) => string | number | null
> = {
  title: (p) => p.title.toLowerCase(),
  due: (p) => dayOf(p.due),
  // The furthest first.
  progress: (p) => (p.progress ? -p.progress[0] / p.progress[1] : null),
};

const progressOf = (done: number, total: number): ProgressOut => ({
  done,
  total,
  percent: (100 * done) / total,
  words: `${done}/${total}`,
});

/** A Projects read of the invented house, grouped by phase, then priority. */
function projectsRead(options: ListOptions): ListResponse {
  const views: ViewOut[] = [
    {
      key: "open",
      label: "Open",
      count: HOUSE_PROJECTS.length,
      sort: "order",
      group: "phase",
    },
    { key: "mine", label: "Mine", count: 5, sort: "order", group: "phase" },
    { key: "done", label: "Done", count: 2, sort: "closed", group: "none" },
  ];
  const sort = options.sort ?? "order";
  const sortedWords =
    sort === "order"
      ? null
      : `Sorted by ${PROJECT_SORTS.find((s) => s.key === sort)?.label ?? sort}`;
  const phase = options.scope?.phase;
  const { projects: all = HOUSE_PROJECTS, tasks = HOUSE_TASKS } = options;
  const projects = phase ? all.filter((p) => phaseId(p.phase) === phase) : all;
  const built = byProjectOrder(
    sortedBy(projects, PROJECT_SORT_VALUES[sort]),
    (p) => p,
  );
  const rows = built.map((p): RowOut => {
    const id = projectId(p.title);
    const v = valuesOf(p);
    const openWork = tasks.some((t) => t.project === p.title && !t.done);
    const cells: Record<string, CellOut | undefined> = {
      title: { text: p.title },
      status: statusCell("project", v.status, p.status, openWork),
      health: { text: p.health[0], tone: p.health[1] },
      who: edited(whoCell(p.who), ownerCell(v, "project")),
      due: edited(cell(p.due), targetCell(v)),
      waits: cell(p.waits),
      place: cell(p.place),
      priority: priorityCell(p.priority),
      phase: phaseCell(phaseId(p.phase), "project"),
      progress: p.progress && {
        text: p.progress.join("/"),
        progress: progressOf(...p.progress),
      },
    };
    return {
      id,
      type: "project",
      link: { kind: "project", id },
      group_key: priorityKey(p.phase, p.priority),
      depth: 0,
      reorder_group: projectGroup(p.phase, p.priority),
      child_reorder_group: stepGroup(p.title),
      has_children: openWork,
      cells: cellsOf(cells),
      meta: metaOf(cells.status, cells.who, cells.due),
    };
  });
  // A phase's page has its group alone.
  const shown = Object.entries(PHASES).filter(
    ([name]) => !phase || phaseId(name) === phase,
  );
  const groups = shown.flatMap(([name, phase]) => {
    const mine = all.filter((p) => p.phase === name);
    const done = mine.reduce((s, p) => s + (p.progress?.[0] ?? 0), 0);
    const total = mine.reduce((s, p) => s + (p.progress?.[1] ?? 0), 0);
    const head = group(phaseId(name), name, mine.length, {
      color: phase.color,
      meta: phase.dates || null,
      is_now: name === NOW_PHASE,
      progress: total ? progressOf(done, total) : null,
      adds: [addItem("project", { phase_id: phaseId(name) })],
    });
    return [
      head,
      ...PRIORITIES.map(([priority, label]) =>
        group(
          priorityKey(name, priority),
          label,
          mine.filter((p) => p.priority === priority).length,
          {
            parent_key: head.key,
            reorder_group: projectGroup(name, priority),
          },
        ),
      ),
    ];
  });
  return {
    kind: "projects",
    view: "open",
    q: options.q ?? null,
    sort,
    group: "phase",
    columns: finish(
      [
        // A slot for the chevron, and one for the mark of a step under the project.
        column("check", "", "check", 60, 60, null),
        column("title", "Project", "title", null, 240, null),
        column("status", "Status", "status", 104, 96, null),
        column("health", "Health", "status", 104, 96, 3),
        column("who", "Who", "who", 176, 120, null),
        column("due", "Due", "date", 128, 80, null),
        column("waits", "Waits on", "text", 240, 160, 4),
        column("place", "Place", "text", 116, 96, 1),
        column("priority", "Priority", "text", 96, 80, 2),
        column("phase", "Phase", "text", 110, 96, 5),
        column("progress", "Progress", "progress", 116, 104, null),
        column("next", "Next", "text", 210, 160, 6, { hidden: true }),
        column("forecast", "Forecast", "date", 92, 80, 7, { hidden: true }),
      ],
      PROJECT_SORTS,
      ["phase", "priority"],
    ),
    groups,
    rows: ordered(rows, !sortedWords),
    total: rows.length,
    next_cursor: null,
    controls: {
      views,
      sorts: PROJECT_SORTS,
      group_bys: [
        { key: "phase", label: "Phase" },
        { key: "priority", label: "Priority" },
        { key: "status", label: "Status" },
        { key: "who", label: "Who" },
        { key: "health", label: "Health" },
        { key: "none", label: "None" },
      ],
      filters: [
        filter(
          "status",
          "Status",
          HOUSE_PROJECTS.map((p) => ({
            value: stateKey(p.status[0]),
            label: p.status[0],
          })),
          options.filters ?? {},
        ),
        filter(
          "who",
          "Who",
          HOUSE_PROJECTS.map((p) => ({ value: partyId(p.who), label: p.who })),
          options.filters ?? {},
        ),
        filter(
          "priority",
          "Priority",
          HOUSE_PROJECTS.map((p) => ({
            value: p.priority ?? "none",
            label: priorityWords(p.priority),
          })),
          options.filters ?? {},
        ),
      ],
    },
    reorders: true,
    sorted_words: sortedWords,
    empty: { title: "No open projects", adds: [addItem("project")] },
  };
}

/** The groups "Move to" offers, as the pickers send them: each phase and priority, then each open project. */
export function placementsRead(): PlacementOut[] {
  const placement = (
    value: string,
    label: string,
    detail: string | null,
    group: OrderGroupBody,
  ): PlacementOut => ({
    value,
    label,
    detail,
    kind: group.kind,
    avatar: null,
    group,
  });
  return [
    ...[...Object.keys(PHASES), null].flatMap((name) =>
      PRIORITIES.map(([priority, words]) =>
        placement(
          priorityKey(name, priority),
          `${name ?? "No phase"} · ${words}`,
          null,
          projectGroup(name, priority),
        ),
      ),
    ),
    ...HOUSE_PROJECTS.map((p) =>
      placement(projectId(p.title), p.title, p.phase, stepGroup(p.title)),
    ),
  ];
}

/** The house's records in order, each task with the id it keeps as it moves. */
export interface House {
  projects: ProjectSpec[];
  tasks: TaskSpec[];
  decisions: DecisionSpec[];
  parties: PartySpec[];
  places: PlaceSpec[];
}

export const newHouse = (): House => ({
  projects: HOUSE_PROJECTS,
  tasks: HOUSE_TASKS.map((t, i) => ({
    ...t,
    id: recordId(t.title, numbered(i)),
  })),
  decisions: HOUSE_DECISIONS,
  parties: HOUSE_PARTIES,
  places: HOUSE_PLACES,
});

/** The house with a record an Add made, last in its group; `id` is the new one's. */
export function addToHouse(
  house: House,
  type: AddOut["type"],
  id: string,
  name: string,
  values: Record<string, unknown>,
): House {
  const { parent_id, phase_id, kind, part_of_id, doer_party_id } =
    values as Record<string, string | null | undefined>;
  const project =
    house.projects.find((p) => projectId(p.title) === parent_id)?.title ?? "";
  if (type === "party") {
    const party = { ...NO_PARTY, name, kind: kind as PartyValues["kind"] };
    return { ...house, parties: [...house.parties, { ...party, id }] };
  }
  if (type === "place") {
    const place = { ...NO_PLACE, name, part_of_id: part_of_id ?? null, id };
    return { ...house, places: [...house.places, place] };
  }
  if (type === "project") {
    const phase =
      Object.keys(PHASES).find((p) => phaseId(p) === phase_id) ?? "Later";
    const made: ProjectSpec = {
      title: name,
      status: NOT_STARTED,
      health: UNKNOWN,
      who: "Alice",
      priority: null,
      phase,
    };
    return { ...house, projects: [...house.projects, made] };
  }
  const made: TaskSpec = { id, title: name, status: READY, who: null, project };
  if (type === "decision") {
    const decision: DecisionSpec = {
      ...made,
      type,
      status: ["To decide", "warning"],
      who: "Either of us",
    };
    return {
      ...house,
      tasks: [...house.tasks, decision],
      decisions: [...house.decisions, decision],
    };
  }
  const who = house.parties.find((p) => partyId(p.name) === doer_party_id);
  return { ...house, tasks: [...house.tasks, { ...made, who: who?.name }] };
}

/** The house with an item moved to a group, next to one of its items, else last in it. */
export function moveInHouse(
  house: House,
  id: string,
  { group, before_id, after_id }: ReorderRequest,
): House {
  const moved = <T>(all: T[], idOf: (item: T) => string, into: object): T[] => {
    const others = all.filter((item) => idOf(item) !== id);
    const item = all.find((item) => idOf(item) === id);
    if (!item) return all;
    const beside = others.findIndex(
      (item) => idOf(item) === (before_id ?? after_id),
    );
    const at = beside < 0 ? others.length : beside + (before_id ? 0 : 1);
    return [...others.slice(0, at), { ...item, ...into }, ...others.slice(at)];
  };
  if (group.kind === "step") {
    const project = house.projects.find(
      (p) => projectId(p.title) === group.parent_id,
    )?.title;
    return {
      ...house,
      tasks: moved(house.tasks, (t) => t.id ?? "", { project }),
    };
  }
  const phase = Object.keys(PHASES).find(
    (name) => phaseId(name) === group.phase_id,
  );
  return {
    ...house,
    projects: moved(house.projects, (p) => projectId(p.title), {
      phase,
      priority: group.priority,
    }),
  };
}

/** The open decisions of the invented house, grouped by project. */
interface DecisionSpec extends TaskSpec {
  waiting?: number;
}

const HOUSE_DECISIONS: DecisionSpec[] = [
  {
    type: "decision",
    project: "Kitchen",
    title: "Countertop",
    status: ["To decide", "warning"],
    who: "Alice",
    due: "Dec 20",
    waiting: 2,
  },
  {
    type: "decision",
    project: "Roof",
    title: "Which shingles go on the roof?",
    status: ["Your move", "warning"],
    who: "Both of us",
  },
  {
    type: "decision",
    project: "Roof",
    title: "Contractor",
    status: ["Decided", "primary"],
    who: "Both of us",
    done: true,
  },
  {
    type: "decision",
    project: "Insurance fixes",
    title:
      "Back steps: handrail or rebuild, or ask the insurer whether a ramp counts?",
    status: ["To decide", "warning"],
    who: "Both of us",
    waiting: 1,
  },
];

/** A Decisions read of the invented house. */
function decisionsRead(options: ListOptions): ListResponse {
  const { decisions = HOUSE_DECISIONS } = options;
  const base = tasksRead({ ...options, tasks: decisions });
  const rows = base.rows.map((row, i) => {
    const spec = decisions.find((d) => d.title === row.cells?.title?.text);
    const id =
      spec?.id ??
      recordId(
        row.cells?.title?.text ?? "",
        `decision-${String(i + 1).padStart(4, "0")}`,
      );
    return {
      ...row,
      id,
      link: { kind: "decision" as const, id },
      cells: {
        ...row.cells,
        ...(spec?.waiting
          ? { waiting_work: { text: String(spec.waiting) } }
          : {}),
      },
    };
  });
  return {
    ...base,
    kind: "decisions",
    view: "to_decide",
    rows,
    columns: base.columns
      .filter((c) => !["owner", "firm_due", "changed"].includes(c.key))
      .flatMap((c) =>
        c.key === "title"
          ? [{ ...c, label: "Decision" }]
          : c.key === "due"
            ? [
                { ...c, drop_rank: null },
                column(
                  "waiting_work",
                  "Tasks waiting",
                  "count",
                  104,
                  88,
                  null,
                  {
                    align: "end",
                  },
                ),
              ]
            : [c],
      ),
    groups: base.groups.map((g) => ({
      ...g,
      adds: g.adds.map(({ defaults }) => {
        const { doer_party_id: who, ...rest } = defaults ?? {};
        return addItem(
          "decision",
          rest as Record<string, string>,
          who ? g.label : undefined,
        );
      }),
    })),
    controls: {
      ...base.controls,
      views: [
        {
          key: "to_decide",
          label: "To decide",
          count: 3,
          sort: "order",
          group: "project",
        },
        {
          key: "decided",
          label: "Decided",
          count: 5,
          sort: "decided",
          group: "none",
        },
        { key: "all", label: "All", count: 11, sort: "order", group: "status" },
      ],
    },
    empty: { title: "Nothing to decide", adds: [addItem("decision")] },
  };
}

/** The values of any record a write may set. */
export type Values = Partial<ItemValues> &
  Partial<PartyValues> &
  Partial<PlaceValues>;

const cellValue = (row: RowOut, key: string) =>
  (row.cells?.[key]?.value as string | undefined) ?? null;
const namesOf = (text: string | null | undefined) => text?.split("; ") ?? [];

/** The values of a party's row, with those given since. */
export const partyOf = (row: RowOut, values: Values): PartyValues => ({
  name: row.cells?.title?.text ?? "",
  kind: cellValue(row, "kind") as PartyValues["kind"],
  trade: cellValue(row, "trade"),
  other_names: namesOf(row.cells?.title?.detail),
  member_of_id: cellValue(row, "member_of"),
  reach_by_id: cellValue(row, "reach_by"),
  referred_by_id: cellValue(row, "referred_by"),
  license: cellValue(row, "license"),
  person_id:
    HOUSE_PARTIES.find((p) => partyId(p.name) === row.id)?.person_id ?? null,
  ...values,
});
/** The values of a place's row, with those given since. */
export const placeOf = (row: RowOut, values: Values): PlaceValues => ({
  name: row.cells?.title?.text ?? "",
  other_names: namesOf(cellValue(row, "other_names")),
  part_of_id: cellValue(row, "part_of"),
  area_key: null,
  ...values,
});

/** The views a new record cannot be in. */
const NO_ADDS = new Set([
  "soon",
  "waiting",
  "by_date",
  "done",
  "decided",
  "working",
  "with_work",
]);

/** A list read of the invented house for a Home table, its Adds where a new row shows. */
export function listRead(
  kind: ListResponse["kind"],
  options: ListOptions = {},
): ListResponse {
  const read = wholeRead(kind, options);
  const narrowed = read.q || Object.keys(options.filters ?? {}).length > 0;
  if (!narrowed && !NO_ADDS.has(options.view ?? read.view)) return read;
  return {
    ...read,
    groups: read.groups.map((g) => ({ ...g, adds: [] })),
    empty: { ...read.empty, adds: [] },
  };
}

function wholeRead(
  kind: ListResponse["kind"],
  options: ListOptions,
): ListResponse {
  switch (kind) {
    case "projects":
      return projectsRead(options);
    case "decisions":
      return decisionsRead(options);
    case "parties":
      return partiesRead(options);
    case "places":
      return placesRead(options);
    case "captures":
      return capturesRead();
    case "review":
      return reviewRead();
    default:
      return tasksRead(options);
  }
}

/** The read with one row changed, as a refetch after a write brings it. */
export function withRow(
  read: ListResponse,
  id: string,
  change: (row: RowOut) => RowOut,
): ListResponse {
  return {
    ...read,
    rows: read.rows.map((row) => (row.id === id ? change(row) : row)),
  };
}

/** The read with no rows, as the server sends it for a view, search or filter with none. */
export function emptyRead(read: ListResponse, title: string): ListResponse {
  return {
    ...read,
    rows: [],
    groups: [],
    total: 0,
    next_cursor: null,
    controls: {
      ...read.controls,
      views: read.controls.views.map((v) => ({ ...v, count: 0 })),
    },
    empty: { title, adds: read.empty.adds },
  };
}

/** The next page of a paged read, merged after the rows already loaded. */
export function nextPage(read: ListResponse, full: ListResponse): ListResponse {
  const loaded = read.rows.length + PAGE_SIZE;
  return {
    ...full,
    rows: full.rows.slice(0, loaded),
    next_cursor: loaded < full.rows.length ? String(loaded) : null,
  };
}

/** The counts read as the server sends it: a figure and attention for Needs you alone. */
export function countsRead(needsYou = 7): PageCountOut[] {
  return [
    { page: "needs_you", count: needsYou, attention: needsYou > 0 },
    ...(
      [
        "projects",
        "tasks",
        "decisions",
        "people",
        "places",
        "captures",
        "review",
      ] as const
    ).map((page) => ({ page, count: null, attention: false })),
  ];
}

// -- People and firms, Places, Inbox, Agent changes, Needs you --

/** A row of one of the read's simpler lists: its cells by column key, with words. */
type Cells = Record<string, Words | CellOut | undefined>;

function cellsOf(cells: Cells): Record<string, CellOut> {
  const out: Record<string, CellOut> = {};
  for (const [key, words] of Object.entries(cells)) {
    if (words === undefined) continue;
    out[key] = typeof words === "string" ? { text: words } : (words as CellOut);
  }
  return out;
}

function simpleRow(
  type: RowOut["type"],
  id: string,
  group_key: string,
  cells: Cells,
  linked = true,
): RowOut {
  const kind = type === "party" || type === "place" ? type : "task";
  const out = cellsOf(cells);
  return {
    id,
    type,
    link: linked ? { kind, id } : null,
    group_key,
    cells: out,
    meta: metaOf(out.status ?? out.kind, out.trade, out.when ?? out.captured),
  };
}

/** An action button of a row, its target the row's own record or change. */
const rowAction = (key: ActionOut["key"], label: string, id: string) => ({
  actions: [{ key, label, target_id: id, primary: false }] as ActionOut[],
});

/** A list read from its parts; every view the read has is listed, the first shown. */
function simpleRead(
  kind: ListResponse["kind"],
  parts: {
    views: ViewOut[];
    columns: ColumnOut[];
    groups: GroupOut[];
    rows: RowOut[];
    group: string;
    group_bys: { key: string; label: string }[];
    sorts: SortOut[];
    grouped: string[];
    empty: string;
    adds?: AddOut[];
  },
): ListResponse {
  const view = parts.views[0];
  return {
    kind,
    view: view.key,
    q: null,
    sort: view.sort,
    group: parts.group,
    columns: finish(parts.columns, parts.sorts, parts.grouped),
    groups: parts.groups,
    rows: parts.rows,
    total: parts.rows.length,
    next_cursor: null,
    controls: {
      views: parts.views,
      sorts: parts.sorts,
      group_bys: parts.group_bys,
      filters: [],
    },
    reorders: false,
    sorted_words: null,
    empty: { title: parts.empty, adds: parts.adds ?? [] },
  };
}

const avatar = (who: Who) => ({ avatar: avatarOf(who) });

/** A person or firm of the house, with what the server works out of its open work. */
interface PartySpec extends PartyValues {
  id?: string;
  work?: { open: string; projects: string; waits?: Words };
}
interface PlaceSpec extends PlaceValues {
  id?: string;
  work?: { open: string; projects: string; firms?: string };
}

const NO_PARTY: PartyValues = {
  name: "",
  kind: "firm",
  trade: null,
  other_names: [],
  member_of_id: null,
  reach_by_id: null,
  referred_by_id: null,
  license: null,
  person_id: null,
};
const NO_PLACE: PlaceValues = {
  name: "",
  other_names: [],
  part_of_id: null,
  area_key: null,
};

const HOUSE_PARTIES: PartySpec[] = [
  {
    ...NO_PARTY,
    name: "Alice",
    kind: "person",
    person_id: IDS.alice,
    work: {
      open: "14",
      projects: "Insurance fixes, Utilities and accounts, Kitchen +4",
    },
  },
  {
    ...NO_PARTY,
    name: "Bob",
    kind: "person",
    person_id: IDS.bob,
    work: { open: "11", projects: "Roof, Move in, Back fence +2" },
  },
  {
    ...NO_PARTY,
    name: "Summit Roofing",
    trade: "Roofing",
    other_names: ["Summit Roofing and Gutters"],
    work: {
      open: "5",
      waits: late("Book a start date"),
      projects: "Roof, Gutters, Solar",
    },
  },
  {
    ...NO_PARTY,
    name: "Pine Street Plumbing",
    trade: "Plumbing",
    work: {
      open: "1",
      waits: "Fix the drip under the kitchen sink",
      projects: "Kitchen",
    },
  },
  {
    ...NO_PARTY,
    name: "Fiberline Internet",
    work: {
      open: "1",
      waits: "Set up internet",
      projects: "Utilities and accounts",
    },
  },
  {
    ...NO_PARTY,
    name: "City building office, permits and inspections desk at the county annex",
    id: partyId("City building office"),
    kind: "agency",
    trade: "Permits and inspections",
    work: { open: "2", projects: "Roof, Insurance fixes" },
  },
  {
    ...NO_PARTY,
    name: "Mail reader",
    kind: "agent",
    trade: "Reads our house email",
  },
];

/** A party's row as its values word it. */
function partyRow({ id, work, ...v }: PartySpec): RowOut {
  const own = id ?? partyId(v.name);
  const { other_names, person: _, ...cells } = partyCells(v, own);
  return simpleRow("party", own, v.kind, {
    title: {
      text: v.name,
      detail: other_names.text,
      avatar:
        v.kind === "agent"
          ? { initials: v.name.charAt(0), tone: "agent" }
          : avatarOf(v.name),
    },
    ...cells,
    open_work: work?.open,
    waits: work?.waits,
    projects: work?.projects,
  });
}

/** People and firms of the invented house, grouped by kind. */
function partiesRead({
  parties = HOUSE_PARTIES,
  group: by = "kind",
}: ListOptions): ListResponse {
  const alone = by === "none";
  const rows = parties
    .map(partyRow)
    .map((row) => (alone ? { ...row, group_key: "none" } : row));
  const adds: AddOut[] = [
    {
      label: "Add person or firm",
      type: "party",
      name_label: "Name",
      ask: {
        field: "kind",
        label: "Kind",
        choices: partyCells(NO_PARTY, "").kind.picker?.choices ?? [],
      },
    },
  ];
  const kinds: [string, string, string][] = [
    ["person", "People", "Add person"],
    ["firm", "Firms", "Add firm"],
    ["agency", "Agencies", "Add agency"],
    ["agent", "Agents", "Add agent"],
  ];
  return simpleRead("parties", {
    views: [
      {
        key: "all",
        label: "All",
        count: rows.length,
        sort: "title",
        group: "kind",
      },
      {
        key: "waiting",
        label: "Waiting on",
        count: 3,
        sort: "asked",
        group: "none",
      },
      {
        key: "working",
        label: "With work",
        count: 6,
        sort: "title",
        group: "kind",
      },
    ],
    columns: [
      column("title", "Name", "title", null, 240, null),
      column("kind", "Kind", "text", 96, 80, 4),
      column("trade", "Trade", "text", 160, 120, 3),
      column("open_work", "Open work", "count", 96, 80, null, { align: "end" }),
      column("waits", "Waiting", "text", 240, 160, 2),
      column("projects", "Projects", "text", 240, 160, 1),
      column("reach_by", "Reach by", "text", 180, 120, 5, { hidden: true }),
      column("member_of", "Part of", "text", 160, 120, 6, { hidden: true }),
      column("referred_by", "Referred by", "text", 160, 120, 7, {
        hidden: true,
      }),
      column("license", "License", "text", 160, 120, 8, { hidden: true }),
    ],
    groups: alone
      ? [group("none", "People and firms", rows.length, { adds })]
      : kinds.map(([key, label, add]) =>
          group(key, label, rows.filter((r) => r.group_key === key).length, {
            adds: [
              {
                label: add,
                type: "party",
                name_label: "Name",
                defaults: { kind: key },
              },
            ],
          }),
        ),
    rows,
    group: by,
    group_bys: [
      { key: "kind", label: "Kind" },
      { key: "none", label: "None" },
    ],
    sorts: [asc("title", "Name"), desc("open_work", "Open work")],
    grouped: alone ? [] : ["kind"],
    empty: "No people or firms",
    adds,
  });
}

const HOUSE_PLACES: PlaceSpec[] = [
  {
    ...NO_PLACE,
    name: "Garage",
    work: { open: "1", projects: "Garage workshop" },
  },
  {
    ...NO_PLACE,
    name: "Whole house",
    work: { open: "3", projects: "Insurance fixes" },
  },
  {
    ...NO_PLACE,
    name: "Kitchen",
    part_of_id: placeId("Whole house"),
    work: {
      open: "6",
      firms:
        "Northfield Cabinet Co, Ridgeline Carpentry, Brightline Electric, Pine Street Plumbing",
      projects: "Kitchen",
    },
  },
  { ...NO_PLACE, name: "Hallways", part_of_id: placeId("Whole house") },
  {
    ...NO_PLACE,
    name: "Primary bedroom closet and the crawl space behind it",
    part_of_id: placeId("Whole house"),
    work: { open: "1", projects: "Paint the bedrooms" },
  },
  {
    ...NO_PLACE,
    name: "Back fence",
    part_of_id: placeId("Yard"),
    work: { open: "2", firms: "Oak Fence Co", projects: "Back fence" },
  },
  {
    ...NO_PLACE,
    name: "Driveway",
    part_of_id: placeId("Yard"),
    work: { open: "1", projects: "Roof" },
  },
];

/** A place's row as its values word it. */
function placeRow({ id, work, ...v }: PlaceSpec): RowOut {
  const own = id ?? placeId(v.name);
  const { area: _, ...cells } = placeCells(v, own);
  return simpleRow("place", own, v.part_of_id ?? "top", {
    title: {
      text: v.name,
      avatar: { initials: v.name.charAt(0), tone: "place" },
    },
    ...cells,
    firms: work?.firms,
    open_work: work?.open,
    projects: work?.projects,
  });
}

/** The places of the invented house, grouped by the place each is part of. */
function placesRead({ places = HOUSE_PLACES }: ListOptions): ListResponse {
  const rows = places.map(placeRow);
  const parents: [string, string][] = [
    ["top", "Not part of another place"],
    [placeId("Whole house"), "Whole house"],
    [placeId("Yard"), "Yard"],
  ];
  return simpleRead("places", {
    views: [
      {
        key: "all",
        label: "All",
        count: rows.length,
        sort: "title",
        group: "part_of",
      },
      {
        key: "with_work",
        label: "With work",
        count: 6,
        sort: "title",
        group: "part_of",
      },
    ],
    columns: [
      column("title", "Place", "title", null, 240, null),
      column("part_of", "Part of", "text", 160, 120, 3),
      column("firms", "Firms", "text", 240, 160, 2),
      column("open_work", "Open work", "count", 96, 80, null, { align: "end" }),
      column("projects", "Projects", "text", 240, 160, 1),
      column("other_names", "Other names", "text", 180, 120, 4, {
        hidden: true,
      }),
    ],
    groups: parents.map(([key, label]) =>
      group(key, label, rows.filter((r) => r.group_key === key).length, {
        adds: [addPlace(key === "top" ? undefined : key)],
      }),
    ),
    rows,
    group: "part_of",
    group_bys: [
      { key: "part_of", label: "Part of" },
      { key: "none", label: "None" },
    ],
    sorts: [asc("title", "Place"), desc("open_work", "Open work")],
    grouped: ["part_of"],
    empty: "No places",
    adds: [addPlace()],
  });
}

/** The Inbox page's open captures of the invented house, Alice's, then Bob's folded. */
function capturesRead(): ListResponse {
  const capture = (text: string, whose: "Alice" | "Bob", day: string) => {
    const id = idOf(5, text);
    return simpleRow(
      "capture",
      id,
      whose === "Alice" ? IDS.alice : IDS.bob,
      {
        title: { text, title: text },
        whose: { text: whose, ...avatar(whose) },
        captured: day,
        actions: {
          actions: [
            { key: "file", label: "File", target_id: id, primary: true },
            { key: "dismiss", label: "Dismiss", target_id: id, primary: false },
          ],
        },
      },
      false,
    );
  };
  const rows = [
    capture("Ask Summit if they haul away the old shingles", "Alice", "Dec 10"),
    capture(
      "We should ask whether the city wants the handrail drawings before or after the roof permit, and whether Summit can bring them",
      "Alice",
      "Dec 14",
    ),
    capture("Drip under the kitchen sink?", "Bob", "Dec 11"),
  ];
  return simpleRead("captures", {
    views: [
      {
        key: "to_file",
        label: "To file",
        count: 3,
        sort: "newest",
        group: "whose",
      },
      {
        key: "filed",
        label: "Filed",
        count: 4,
        sort: "handled",
        group: "none",
      },
      {
        key: "dismissed",
        label: "Dismissed",
        count: 1,
        sort: "handled",
        group: "none",
      },
    ],
    columns: [
      column("title", "What", "title", null, 240, null),
      column("whose", "Whose", "who", 150, 120, 2),
      column("captured", "Added", "date", 92, 80, 1),
      column("actions", "", "actions", 168, 168, null),
    ],
    groups: [
      group(IDS.alice, "Alice", 2),
      group(IDS.bob, "Bob", 1, { folded: true }),
    ],
    rows,
    group: "whose",
    group_bys: [
      { key: "whose", label: "Whose" },
      { key: "none", label: "None" },
    ],
    sorts: [desc("newest", "Newest first")],
    grouped: ["whose"],
    empty: "Inbox is empty",
  });
}

/** The agent changes on Alice's items, by day, a run folded in its own group. */
function reviewRead(): ListResponse {
  const change = (
    group: string,
    title: string,
    what: string,
    by: string,
    source: string,
    why: string,
    more: Cells = {},
  ) => {
    const id = idOf(4, title + what);
    return simpleRow("change", id, group, {
      title,
      what,
      who: { text: by, avatar: { initials: by.charAt(0), tone: "agent" } },
      source,
      why: { text: why, title: why },
      when: group === "today" ? "Dec 17" : "Dec 16",
      actions: rowAction("undo", "Undo", id),
      ...more,
    });
  };
  const rows = [
    change(
      "today",
      "Book movers",
      "Booked Feb 20",
      "Mail reader",
      "email from Two Rivers Moving",
      "Movers confirmed by email",
    ),
    change(
      "today",
      "Ask the city whether the back-steps handrail needs its own permit or can ride on the roof permit",
      "Waits on City building office, asked Dec 10",
      "Alice's agent",
      "chat",
      "Alice asked to track the permit",
    ),
    change(
      "yesterday",
      "Kitchen",
      "Priority Should",
      "Alice's agent",
      "chat",
      "Roof first, kitchen after the move",
      { now: { text: "Must", tone: "warning" }, actions: undefined },
    ),
    change(
      "yesterday",
      "Two Rivers Moving",
      "Added with Kind Firm · Trade Moving",
      "Mail reader",
      "email from Two Rivers Moving",
      "Named in the moving quote",
      { actions: undefined },
    ),
    change(
      "run",
      "Roof",
      "Phase Move-in",
      "planner",
      "chat",
      "Sort the tracker into phases",
    ),
  ];
  return simpleRead("review", {
    views: [
      {
        key: "mine",
        label: "Mine",
        count: null,
        sort: "newest",
        group: "when",
      },
      { key: "all", label: "All", count: null, sort: "newest", group: "when" },
    ],
    columns: [
      column("title", "Record", "title", null, 240, null),
      column("what", "Change", "text", 240, 180, null),
      column("now", "Now", "text", 140, 100, null),
      column("who", "By", "who", 150, 120, 3),
      column("source", "Source", "text", 180, 120, 1),
      column("why", "Why", "text", 240, 160, 2),
      column("when", "When", "date", 92, 80, 4),
      column("actions", "", "actions", 140, 140, null),
    ],
    groups: [
      group("today", "Today", 2),
      group("yesterday", "Yesterday", 2),
      group("run", "Sort the tracker into phases", 1, {
        color: "warning",
        meta: "Dec 7, 9:12–9:31",
        folded: true,
      }),
    ],
    rows,
    group: "when",
    group_bys: [
      { key: "when", label: "When" },
      { key: "who", label: "By" },
      { key: "record", label: "Record" },
      { key: "none", label: "None" },
    ],
    sorts: [desc("newest", "When")],
    grouped: ["when"],
    empty: "No agent changes on Alice's items",
  });
}

/** What needs Alice now, in its four sections; with `empty`, none. */
export function needsRead({ empty = false } = {}): NeedsYouResponse {
  const tasks = HOUSE_TASKS;
  const task = (title: string, why?: string) => {
    const spec = tasks.find((t) => t.title === title) as TaskSpec;
    const row = taskRow(spec, "to_do", recordId(title, idOf(3, title)));
    return {
      ...row,
      cells: {
        ...row.cells,
        when: row.cells?.due ?? { text: "" },
        ...(why ? { why: { text: why } } : {}),
      },
    };
  };
  const proposal = task("Insulate the attic while the roof is open");
  const decision = (
    title: string,
    who: Who,
    when: string | undefined,
    why: string,
    status: string,
  ) =>
    simpleRow("decision", recordId(title, idOf(2, title)), "to_decide", {
      check: { value: "open" },
      title,
      status: { text: status, tone: "warning" },
      who: { text: who, ...avatar(who) },
      when,
      why,
      project: title === "Countertop" ? "Kitchen" : "Roof",
    });
  const sections: SectionOut[] = [
    {
      key: "to_do",
      title: "To do",
      count: 4,
      color: "primary",
      meta: null,
      more: null,
      rows: [
        task("Book a start date", "Asked Dec 2"),
        task(
          "Send photos of every fix to the insurer",
          "After: Get the insurer's list of fixes",
        ),
        {
          ...proposal,
          toggle: null,
          cells: {
            ...proposal.cells,
            actions: {
              actions: [
                {
                  key: "yes",
                  label: "Yes",
                  target_id: proposal.id,
                  primary: true,
                  defaults: { status: "open" },
                  expect_status: "proposed",
                },
                {
                  key: "no",
                  label: "No",
                  target_id: proposal.id,
                  primary: false,
                  defaults: { status: "dropped" },
                  expect_status: "proposed",
                },
              ],
            },
          },
        },
        task(
          "Ask the city whether the back-steps handrail needs its own permit or can ride on the roof permit",
          "City building office · asked Dec 10",
        ),
      ],
    },
    {
      key: "to_decide",
      title: "To decide",
      count: 2,
      color: "warning",
      meta: "1 more waits on other items",
      more: null,
      rows: [
        decision("Countertop", "Alice", "Dec 20", "2 tasks wait", "To decide"),
        decision(
          "Roof color",
          "Both of us",
          undefined,
          "Bob chose White",
          "Your move",
        ),
      ],
    },
    {
      key: "captures_to_file",
      title: "Inbox",
      count: 1,
      color: "neutral",
      meta: null,
      more: null,
      rows: [
        simpleRow(
          "capture",
          idOf(5, "Drip under the kitchen sink?"),
          "captures_to_file",
          {
            title: {
              text: "Drip under the kitchen sink?",
              title: "Drip under the kitchen sink?",
            },
            who: { text: "Bob's", ...avatar("Bob") },
            when: "Dec 11",
            actions: rowAction(
              "file",
              "File",
              idOf(5, "Drip under the kitchen sink?"),
            ),
          },
          false,
        ),
      ],
    },
    {
      key: "agent_changes",
      title: "Agent changes",
      count: 7,
      color: "neutral",
      meta: null,
      more: { label: "See all", list: "review", query: {} },
      rows: [
        {
          ...simpleRow("run", idOf(4, "run"), "agent_changes", {
            title: "Sort the tracker into phases",
            who: { text: "planner", avatar: { initials: "P", tone: "agent" } },
            when: "Dec 7",
            why: "40 changes",
          }),
          link: { kind: "review", id: idOf(4, "run"), group: "run" },
        },
        simpleRow("change", idOf(4, "Book movers"), "agent_changes", {
          title: "Book movers",
          who: {
            text: "Mail reader",
            avatar: { initials: "M", tone: "agent" },
          },
          when: "Dec 8",
          why: "Booked Feb 20",
          project: "Move in",
          actions: rowAction("undo", "Undo", idOf(4, "Book movers")),
        }),
      ],
    },
  ];
  return {
    imported: empty ? null : "12 statuses unchecked since the Dec 1 import",
    q: null,
    columns: [
      column("check", "", "check", 36, 36, null),
      column("title", "What", "title", null, 240, null),
      column("status", "Status", "status", 104, 96, null),
      column("who", "Who", "who", 150, 120, 2),
      column("when", "When", "date", 92, 80, null),
      column("why", "Why", "text", 240, 160, null),
      column("project", "Project", "text", 150, 120, 1),
      column("actions", "", "actions", 112, 112, null),
    ],
    sections: empty ? [] : sections,
    empty: { title: "Nothing needs Alice now", adds: [] },
  };
}
