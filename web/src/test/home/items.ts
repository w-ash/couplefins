/**
 * An item, a party and a place of the invented house as the server's cells and fields word it
 * (`use_cases/home/cells.py`, `record_lists.py` and `record.py`): its stored values, the cell of each field
 * with the picker that edits it, and a record's fields in order. The fake API edits the
 * values, and the reads word them again.
 */
import type {
  AddOut,
  AvatarOut,
  CellKind,
  CellOut,
  ChoiceOut,
  Color,
  DateKind,
  FieldOut,
  ItemStatus,
  ItemType,
  PartyKind,
  PickerOut,
  PickersKey,
  Pick as PickKind,
  Priority,
  Tone,
  WriteOut,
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

/** An invented record id, the same for the same kind and words in every read. */
export function idOf(kind: number, words: string): string {
  let hash = 0;
  for (const ch of words) hash = (hash * 31 + ch.charCodeAt(0)) >>> 0;
  return `${kind}0000000-0000-4000-8000-${hash.toString(16).padStart(12, "0")}`;
}
/** The rows a record builder makes a record for, by title: they carry its id. */
const RECORD_IDS: Record<string, string> = {
  "Book a start date": IDS.task,
  Roof: IDS.project,
  Kitchen: IDS.kitchen,
  "Which shingles go on the roof?": IDS.decision,
};
export const recordId = (title: string, id: string) => RECORD_IDS[title] ?? id;
export const projectId = (title: string) => recordId(title, idOf(9, title));
export const phaseId = (name: string) =>
  name === "Move-in" ? IDS.phase : idOf(8, name);
const PARTY_IDS: Record<string, string> = {
  "Summit Roofing": IDS.firm,
  "Larkspur Painting": IDS.painter,
};
export const partyId = (name: string) => PARTY_IDS[name] ?? idOf(7, name);

/** Phases, in order, with their color and dates; Move-in is now. */
export const PHASES: Record<string, { color: Color; dates: string }> = {
  Close: { color: "chart-0", dates: "Nov 1 – Nov 30" },
  "Move-in": { color: "chart-2", dates: "Dec 1 – Jan 15" },
  "After the refinance": {
    color: "chart-3",
    dates: "Jan 16 – Mar 31",
  },
  "Year 1": { color: "chart-4", dates: "Apr 1 – Dec 31, 2027" },
  Later: { color: "neutral", dates: "" },
};
const PHASE_NAMES = Object.keys(PHASES);
/** The people and firms a picker offers, by name, each with its trade. */
export const PARTIES: [name: string, trade: string | null][] = [
  ["Alice", null],
  ["Bob", null],
  ["Brightline Internet", null],
  ["City building office", "Permits and inspections"],
  ["Harbor Mutual", "Insurance"],
  ["Larkspur Painting", "Painting"],
  ["Oak Fence Co", "Fencing"],
  ["Pine Street Plumbing", "Plumbing"],
  ["Summit Roofing", "Roofing"],
  ["Two Rivers Moving", "Moving"],
  ["Warmway Heating", "Heating"],
];
const PEOPLE = { [IDS.alice]: "Alice", [IDS.bob]: "Bob" } as Record<
  string,
  string
>;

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

// -- Days --

/** Today, in every read. */
const TODAY = "2026-12-17";

const MONTHS = "JanFebMarAprMayJunJulAugSepOctNovDec";
/** A day as the house's reads word it: "Dec 9"; "Dec 31, 2027" over six months away. */
export function dayWords(day: string): string {
  const [year, month, date] = day.split("-").map(Number);
  const words = `${MONTHS.slice((month - 1) * 3, month * 3)} ${date}`;
  const months = (year - 2026) * 12 + month - 12 + (date > 17 ? 0.5 : 0);
  return Math.abs(months) > 6 ? `${words}, ${year}` : words;
}
/** The day of its words; with no year, December is this year's and the rest next. */
export function dayOfWords(words: string): string {
  const [, name, date, year] = words.match(/^(\w{3}) (\d+)(?:, (\d+))?$/) ?? [];
  const month = MONTHS.indexOf(name) / 3 + 1;
  const of = year ?? (month >= 11 ? "2026" : "2027");
  return `${of}-${String(month).padStart(2, "0")}-${date.padStart(2, "0")}`;
}

// -- An item's stored values, by the names its writes use --

/** One of an item's dates, with its source. */
interface OwnDate {
  value: string | null;
  source: string;
}

export interface ItemValues {
  title: string;
  status: ItemStatus;
  notes: string | null;
  owner_person_id: string | null;
  doer_party_id: string | null;
  waiting_on_party_id: string | null;
  asked_on: string | null;
  expect_by: string | null;
  target: string | null;
  firm_due: string | null;
  firm_due_set_by_party_id: string | null;
  lead_time_days: string | number | null;
  pick: PickKind | null;
  decided_by: string | null;
  fallback_option_id: string | null;
  phase_id: string | null;
  priority: Priority | null;
  project: string | null;
  dates: Partial<Record<DateKind, OwnDate>>;
}

/** An item with nothing set. */
export const BARE: ItemValues = {
  title: "",
  status: "open",
  notes: null,
  owner_person_id: null,
  doer_party_id: null,
  waiting_on_party_id: null,
  asked_on: null,
  expect_by: null,
  target: null,
  firm_due: null,
  firm_due_set_by_party_id: null,
  lead_time_days: null,
  pick: null,
  decided_by: null,
  fallback_option_id: null,
  phase_id: null,
  priority: null,
  project: null,
  dates: {},
};

type Kind = "task" | "decision" | "project";

// -- Pickers --

const item = (field: string): WriteOut => ({ route: "item", field });
const menu = (
  field: string,
  choices: ChoiceOut[],
  route: WriteOut["route"] = "item",
): PickerOut => ({
  kind: "choice",
  write: { route, field },
  choices,
});
const choice = (value: string | null, label: string): ChoiceOut => ({
  value,
  label,
  tone: null,
});
const search = (
  write: WriteOut,
  pickers_key: PickersKey,
  none: string | null,
  omits?: string[],
): PickerOut => ({
  kind: "search",
  pickers_key,
  omits,
  write,
  ...(none && { choices: [choice(null, none)] }),
});
const party = (
  write: WriteOut,
  none: string | null = "No one",
  omits?: string[],
) => search(write, "parties", none, omits);
export const textPicker = (
  field: string,
  nullable = false,
  route: WriteOut["route"] = "item",
): PickerOut => ({
  kind: "text",
  write: { route, field },
  nullable,
});
const datePicker = (
  field: string,
  value: string | null,
  nullable = true,
): PickerOut => ({
  kind: "date",
  write: item(field),
  nullable,
  why_required: value !== null,
  past: field === "asked_on",
});
const SETTER = item("firm_due_set_by_party_id");

const PERSON_CHOICES = Object.entries(PEOPLE).map(([id, name]) =>
  choice(id, name),
);
const STATUS_LABELS: Record<ItemStatus, string> = {
  proposed: "Proposed",
  open: "Open",
  on_hold: "On hold",
  done: "Done",
  dropped: "Dropped",
  decided: "Decided",
  final: "Final",
  merged: "Merged",
};
/** The statuses a plain write sets, in order. */
const PLAIN: ItemStatus[] = ["proposed", "open", "on_hold", "done", "dropped"];
const PRIORITY_LABELS: Record<Priority, string> = {
  must: "Must",
  should: "Should",
  could: "Could",
  wont: "Won't",
};
/** The statuses where an item needs no owner. */
const OWNERLESS = new Set<ItemStatus>([
  "proposed",
  "done",
  "dropped",
  "merged",
  "final",
]);

// -- Cells --

/** Words, with the value a picker starts from. */
const words = (text: string, value: string | null = text): CellOut => ({
  text,
  value,
});

const dayCell = (
  day: string | null | undefined,
  more: Partial<CellOut> = {},
): CellOut => (day ? { ...words(dayWords(day), day), ...more } : {});

/** A day of an open item that passed is late. */
const lateTone = (v: ItemValues, day: string | null): Partial<CellOut> =>
  day && day < TODAY && (v.status === "open" || v.status === "on_hold")
    ? { tone: "destructive" }
    : {};

export const partyName = (id: string | null | undefined) =>
  PARTIES.find(([name]) => partyId(name) === id)?.[0];

const partyCell = (id: string | null): CellOut => {
  const name = partyName(id);
  if (!id || !name) return {};
  return {
    ...words(name, id),
    avatar: avatarOf(name),
    link: { kind: "party", id },
  };
};

/** A status: its state's words, and the statuses a plain write may move it to. */
export function statusCell(
  kind: Kind,
  status: ItemStatus,
  state: [string, Tone],
  openWork = false,
): CellOut {
  const offered = PLAIN.filter(
    (s) => s === status || s !== "done" || !(kind === "decision" || openWork),
  );
  return {
    text: state[0],
    tone: state[1],
    value: status,
    picker: PLAIN.includes(status)
      ? menu(
          "status",
          // The one there is now reads as the cell does.
          offered.map((s) =>
            choice(s, s === status ? state[0] : STATUS_LABELS[s]),
          ),
        )
      : null,
  };
}

/** The state of a status no work or date changes. */
export const STATES: Partial<Record<ItemStatus, [string, Tone]>> = {
  proposed: ["Proposed", "muted"],
  on_hold: ["On hold", "muted"],
  done: ["Done", "muted"],
  dropped: ["Dropped", "muted"],
};

export function doerCell(id: string | null): CellOut {
  const picker = party(item("doer_party_id"));
  if (!id) return { text: "Nobody yet", tone: "muted", picker };
  const trade = PARTIES.find(([name]) => partyId(name) === id)?.[1];
  return { ...partyCell(id), ...(trade && { detail: trade }), picker };
}

export function decidesCell(rule: string | null): CellOut {
  const name =
    rule === "both" ? "Both of us" : rule ? PEOPLE[rule] : "Either of us";
  return {
    ...words(name, rule),
    avatar: avatarOf(name),
    picker: menu("decided_by", [
      ...PERSON_CHOICES,
      choice("both", "Both of us"),
      choice(null, "Either of us"),
    ]),
  };
}

export function ownerCell(v: ItemValues, kind: Kind): CellOut {
  const name = v.owner_person_id && PEOPLE[v.owner_person_id];
  const cell: CellOut = name
    ? { ...words(name, v.owner_person_id), avatar: avatarOf(name) }
    : {};
  if (kind === "task")
    return name ? { ...cell, detail: "from the project" } : cell;
  const none = OWNERLESS.has(v.status) ? [choice(null, "No one")] : [];
  return {
    ...cell,
    picker: menu("owner_person_id", [...PERSON_CHOICES, ...none]),
  };
}

export function phaseCell(id: string | null, kind: Kind): CellOut {
  const name = PHASE_NAMES.find((n) => phaseId(n) === id);
  const cell: CellOut =
    id && name ? { ...words(name, id), link: { kind: "phase", id } } : {};
  if (kind !== "project") return cell;
  return {
    ...cell,
    picker: menu("phase_id", [
      ...PHASE_NAMES.map((n) => choice(phaseId(n), n)),
      choice(null, "No phase"),
    ]),
  };
}

export const priorityCell = (priority: Priority | null): CellOut => ({
  ...(priority && words(PRIORITY_LABELS[priority], priority)),
  picker: menu("priority", [
    ...Object.entries(PRIORITY_LABELS).map(([k, label]) => choice(k, label)),
    choice(null, "No priority"),
  ]),
});

/** A step's project; a settled step keeps its own. */
export function projectCell(title: string, settled = false): CellOut {
  const id = projectId(title);
  return {
    ...words(title, id),
    link: { kind: "project", id },
    picker: settled ? null : search({ route: "parent" }, "projects", null),
  };
}

export const targetCell = (v: ItemValues): CellOut => ({
  ...dayCell(v.target, lateTone(v, v.target)),
  picker: datePicker("target", v.target),
});

export function firmDueCell(v: ItemValues): CellOut {
  const setter = partyCell(v.firm_due_set_by_party_id).text;
  return {
    ...dayCell(v.firm_due, lateTone(v, v.firm_due)),
    ...(setter && { title: `Set by ${setter}` }),
    picker: {
      ...datePicker("firm_due", v.firm_due),
      write: {
        ...item("firm_due"),
        also_clear: { firm_due_set_by_party_id: null },
      },
      next: v.firm_due
        ? null
        : { label: "Set by", picker: party(SETTER, null) },
    },
  };
}

/** One of the item's dates, with its source as its detail unless `detail` words it. */
export function ownDateCell(
  v: ItemValues,
  kind: DateKind,
  detail: string | null | undefined = v.dates[kind]?.source,
): CellOut {
  const found = v.dates[kind];
  const day = found?.value ?? null;
  return {
    ...dayCell(day, { ...lateTone(v, day), ...(detail && { detail }) }),
    picker: {
      kind: "date",
      write: { route: "item_date", date_kind: kind },
      nullable: true,
      why_required: day !== null,
      source_required: true,
      source: found?.source || null,
      past: kind === "started",
    },
  };
}

/** A task's next date, edited as the date it is; with none, its finish. */
export function dueCell(v: ItemValues): CellOut {
  const finish = v.dates.finish?.value;
  const booked = v.dates.booked?.value;
  if (v.firm_due && !(finish && finish < v.firm_due)) return firmDueCell(v);
  return booked && !finish
    ? ownDateCell(v, "booked", "booked")
    : ownDateCell(v, "finish", null);
}

const waitingOnCell = (v: ItemValues): CellOut => ({
  ...partyCell(v.waiting_on_party_id),
  picker: party({
    ...item("waiting_on_party_id"),
    ...(v.waiting_on_party_id === null && { also: { asked_on: TODAY } }),
    also_clear: { asked_on: null, expect_by: null },
  }),
});

const waitDayCell = (
  v: ItemValues,
  field: "asked_on" | "expect_by",
): CellOut => ({
  ...dayCell(v[field]),
  picker: v.waiting_on_party_id
    ? datePicker(field, v[field], field === "expect_by")
    : null,
});

// -- A record's fields --

/** Each field's cell kind by its key, as the server words it; any other is text. */
const FIELD_KINDS: Record<string, CellKind> = {
  ...Object.fromEntries(
    [
      "who",
      "owner",
      "set_by",
      "waits",
      "member_of",
      "reach_by",
      "referred_by",
    ].map((k) => [k, "who"]),
  ),
  ...Object.fromEntries(
    [
      "firm_due",
      "asked_on",
      "expect_by",
      "target",
      "can_start",
      "changed",
      "forecast",
      "starts_on",
      "ends_on",
      "start",
      "finish",
      "booked",
      "started",
    ].map((k) => [k, "date"]),
  ),
  progress: "progress",
  waiting_work: "count",
  health: "status",
};

/** A field as the record read sends it; an empty one few need waits in the details. */
export const field = (
  key: string,
  label: string,
  cell: CellOut,
  rare = false,
): FieldOut => ({
  key,
  label,
  kind: FIELD_KINDS[key] ?? "text",
  cell,
  more: !cell.text && !cell.progress && (rare || !cell.picker),
});

// -- Adds --

/**
 * What an Add makes: an item, which asks for its project where nothing gives its parent,
 * and then says for `whom` it is.
 */
export const addItem = (
  type: ItemType,
  defaults: Record<string, string> = {},
  whom?: string,
): AddOut => ({
  label:
    whom && !defaults.parent_id ? `Add ${type} for ${whom}` : `Add ${type}`,
  type,
  name_label: "Title",
  defaults: {
    ...((type === "project" || type === "decision") && {
      owner_person_id: IDS.alice,
    }),
    ...(type === "decision" && { pick: "one" }),
    ...defaults,
  },
  ...(type !== "project" &&
    !defaults.parent_id && {
      ask: { field: "parent_id", label: "Project", pickers_key: "projects" },
    }),
});
/** What a project's steps add. */
export const stepAdds = (parent_id: string): AddOut[] => [
  addItem("task", { parent_id }),
  addItem("decision", { parent_id }),
];
export const addPlace = (part_of_id?: string): AddOut => ({
  label: "Add place",
  type: "place",
  name_label: "Name",
  defaults: part_of_id ? { part_of_id } : {},
});

// -- People, firms, and places --

/** A person's or firm's stored values. */
export interface PartyValues {
  name: string;
  kind: PartyKind;
  trade: string | null;
  other_names: string[];
  member_of_id: string | null;
  reach_by_id: string | null;
  referred_by_id: string | null;
  license: string | null;
  person_id: string | null;
}
export interface PlaceValues {
  name: string;
  other_names: string[];
  part_of_id: string | null;
  area_key: string | null;
}

/** The house's places, by name, each with the one it is part of. */
export const PLACES: [name: string, partOf: string | null][] = [
  ["Attic", "Roof"],
  ["Back fence", "Yard"],
  ["Driveway", "Yard"],
  ["Garage", null],
  ["Hallways", "Whole house"],
  ["Kitchen", "Whole house"],
  ["Primary bedroom closet and the crawl space behind it", "Whole house"],
  ["Roof", "Whole house"],
  ["Whole house", null],
  ["Yard", null],
];
const PLACE_IDS: Record<string, string> = {
  Attic: IDS.attic,
  Roof: IDS.place,
  "Whole house": IDS.house,
};
export const placeId = (name: string) => PLACE_IDS[name] ?? idOf(6, name);

const PARTY_KINDS: Record<PartyKind, string> = {
  person: "Person",
  firm: "Firm",
  agency: "Agency",
  group: "Group",
  agent: "Agent",
  other: "Other",
};

/** Words that may be none, edited as they are. */
const textCell = (
  route: WriteOut["route"],
  field: string,
  text: string | null,
): CellOut => ({
  ...(text && words(text)),
  picker: textPicker(field, true, route),
});
const namesCell = (route: WriteOut["route"], names: string[]): CellOut => {
  const cell = textCell(route, "other_names", names.join("; "));
  return { ...cell, picker: cell.picker && { ...cell.picker, separator: ";" } };
};

/** Each field of a party but its name, by its key; `id` is the party's own. */
export function partyCells(
  v: PartyValues,
  id: string,
): Record<string, CellOut> {
  const named = (field: string, value: string | null, none: string) => ({
    ...partyCell(value),
    picker: party({ route: "party", field }, none, [id]),
  });
  return {
    kind: {
      ...words(PARTY_KINDS[v.kind], v.kind),
      picker: menu(
        "kind",
        Object.entries(PARTY_KINDS).map(([k, label]) => choice(k, label)),
        "party",
      ),
    },
    trade: textCell("party", "trade", v.trade),
    other_names: namesCell("party", v.other_names),
    member_of: named("member_of_id", v.member_of_id, "None"),
    reach_by: named("reach_by_id", v.reach_by_id, "No one"),
    referred_by: named("referred_by_id", v.referred_by_id, "No one"),
    license: textCell("party", "license", v.license),
    person: {
      ...(v.person_id && {
        ...words(PEOPLE[v.person_id], v.person_id),
        avatar: avatarOf(PEOPLE[v.person_id]),
      }),
      picker: menu(
        "person_id",
        [...PERSON_CHOICES, choice(null, "No")],
        "party",
      ),
    },
  };
}

/** Each field of a place but its name, by its key; `id` is the place's own. */
export function placeCells(
  v: PlaceValues,
  id: string,
): Record<string, CellOut> {
  const isInside = (name: string): boolean => {
    const above = PLACES.find(([n]) => n === name)?.[1];
    return placeId(name) === id || (!!above && isInside(above));
  };
  const parent = PLACES.find(([name]) => placeId(name) === v.part_of_id)?.[0];
  return {
    part_of: {
      ...(parent &&
        v.part_of_id && {
          ...words(parent, v.part_of_id),
          link: { kind: "place", id: v.part_of_id },
        }),
      picker: search(
        { route: "place", field: "part_of_id" },
        "places",
        "None",
        PLACES.filter(([name]) => isInside(name)).map(([name]) =>
          placeId(name),
        ),
      ),
    },
    other_names: namesCell("place", v.other_names),
    area: textCell("place", "area_key", v.area_key),
  };
}

const PARTY_LABELS = {
  kind: "Kind",
  trade: "Trade",
  other_names: "Other names",
  member_of: "Part of",
  reach_by: "Reach by",
  referred_by: "Referred by",
  license: "License",
  person: "Is one of us",
};
const PLACE_LABELS = {
  part_of: "Part of",
  other_names: "Other names",
  area: "Area",
};
const fieldsOf = (
  labels: Record<string, string>,
  cells: Record<string, CellOut>,
) =>
  Object.entries(labels).map(([key, label]) => field(key, label, cells[key]));
export const partyFields = (v: PartyValues, id: string) =>
  fieldsOf(PARTY_LABELS, partyCells(v, id)).filter(
    (f) => f.key !== "person" || v.kind === "person" || v.person_id,
  );
export const placeFields = (v: PlaceValues, id: string) =>
  fieldsOf(PLACE_LABELS, placeCells(v, id));

/** An item's notes, shown in their own place, set or not. */
export const notesField = ({ notes }: ItemValues): FieldOut =>
  field("notes", "Notes", {
    ...(notes && words(notes)),
    picker: textPicker("notes", true),
  });

/** The cells the server works out, by field key. */
type Computed = Record<string, CellOut>;

/** The fields every item has that few need. */
function rareFields(v: ItemValues, kind: Kind, computed: Computed): FieldOut[] {
  const labels: Record<DateKind, string> = {
    booked: "Booked",
    start: "Start",
    started: "Started",
    finish: "Finish",
  };
  const dates: DateKind[] = ["booked", "start", "started"];
  if (kind !== "task") dates.push("finish");
  const days = v.lead_time_days;
  return [
    field("firm_due", "Firm due", firmDueCell(v), true),
    field(
      "set_by",
      "Set by",
      {
        ...partyCell(v.firm_due_set_by_party_id),
        picker: v.firm_due ? party(SETTER, null) : null,
      },
      true,
    ),
    field(
      "waits",
      "Waits on",
      waitingOnCell(v),
      kind === "project" || v.status === "done" || v.status === "dropped",
    ),
    field("asked_on", "Asked", waitDayCell(v, "asked_on"), true),
    field("expect_by", "Expected", waitDayCell(v, "expect_by"), true),
    ...dates.map((d) => field(d, labels[d], ownDateCell(v, d), true)),
    ...(kind === "task"
      ? [field("target", "Target", targetCell(v), true)]
      : []),
    field(
      "lead_time",
      "Lead time (days)",
      {
        ...(days !== null && words(String(days))),
        picker: textPicker("lead_time_days", true),
      },
      true,
    ),
    ...(computed.can_start
      ? [field("can_start", "Can start", computed.can_start)]
      : []),
  ];
}

/**
 * An item's fields in the server's order. `computed` holds the cells the server works
 * out, and `options` a decision's, for its fallback.
 */
export function itemFields(
  kind: Kind,
  v: ItemValues,
  computed: Computed = {},
  options: { id: string; title: string }[] = [],
): FieldOut[] {
  const of = (key: string, label: string) =>
    field(key, label, computed[key] ?? {});
  const changed = of("changed", "Changed");
  const places = computed.places ? [of("places", "Places")] : [];
  const phase = field("phase", "Phase", phaseCell(v.phase_id, kind));
  const rare = rareFields(v, kind, computed);
  if (kind === "project") {
    return [
      field("owner", "Who", ownerCell(v, kind)),
      phase,
      field("priority", "Priority", priorityCell(v.priority)),
      field("target", "Due", targetCell(v)),
      of("progress", "Progress"),
      of("next", "Next"),
      of("forecast", "Forecast"),
      of("health", "Health"),
      ...places,
      ...rare,
      changed,
    ];
  }
  const project = field(
    "project",
    "Project",
    v.project ? projectCell(v.project, v.status === "done") : {},
  );
  if (kind === "task") {
    return [
      field("who", "Who", doerCell(v.doer_party_id)),
      field("owner", "Owner", ownerCell(v, kind)),
      field("finish", "Due", ownDateCell(v, "finish")),
      project,
      phase,
      ...places,
      ...rare,
      changed,
    ];
  }
  const fallback = options.find((o) => o.id === v.fallback_option_id);
  return [
    of("outcome", "Outcome"),
    of("decided", "Decided"),
    field("who", "Who", decidesCell(v.decided_by)),
    field("owner", "Owner", ownerCell(v, kind)),
    field("target", "Due", targetCell(v)),
    of("waiting_work", "Tasks waiting"),
    project,
    phase,
    ...places,
    ...rare,
    {
      ...field("pick", "Pick", {
        ...(v.pick && words(v.pick === "one" ? "One" : "Any", v.pick)),
        picker: menu("pick", [choice("one", "One"), choice("any", "Any")]),
      }),
      more: true,
    },
    {
      ...field("fallback", "Fallback", {
        ...(fallback && words(fallback.title, fallback.id)),
        picker: options.length
          ? menu("fallback_option_id", [
              ...options.map((o) => choice(o.id, o.title)),
              ...(v.firm_due ? [] : [choice(null, "None")]),
            ])
          : null,
      }),
      more: true,
    },
    changed,
  ];
}
