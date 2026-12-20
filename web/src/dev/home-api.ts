/**
 * The fake API of the dev fixture route: the page's `fetch` of `/api/v1/…` answered
 * from the builders, as the server would, with no network. It holds the house's
 * changes, so a field's write shows in the next reads till its Undo, and answers what
 * the shell reads (the health check with chat on, the token warnings, the persons). The
 * event stream stays silent, but for another person's change. A test asks the house for
 * that, for a refusal, and for slow writes, through `window.fakeHome` (`FakeHome`).
 */
import type {
  AddOut,
  GroupOut,
  ItemStatus,
  ListKind,
  ListResponse,
  RecordListOut,
  RecordResponse,
  ReorderRequest,
  RowOut,
} from "@/api/generated/model";
import { useIdentityStore } from "@/lib/identity";
import {
  addToHouse,
  countsRead,
  emptyRead,
  type ListOptions,
  listRead,
  moveInHouse,
  needsRead,
  newHouse,
  PAGE_SIZE,
  partyOf,
  placementsRead,
  placeOf,
  type Values,
  withValues,
} from "@/test/home/builders";
import { IDS, phaseId, projectId } from "@/test/home/items";
import {
  decisionRecord,
  historyRead,
  partyRecord,
  pickersRead,
  placeRecord,
  projectRecord,
  RECORD_BUILDERS,
  TASK,
  taskRecord,
} from "@/test/home/record-builders";

/** How the fake API answers a record read: with its record, never, or a failure. */
export type Answer = RecordResponse | "pending" | 404 | 500;

/** Record reads answered as set, by path, before the house's own. */
export const answers = new Map<string, Answer>();

/**
 * What the scenario asks of the house: Needs you with nothing in it, or every list empty
 * under these words.
 */
export const house: { nothingNeeded: boolean; empty: string | null } = {
  nothingNeeded: false,
  empty: null,
};

/** The house's records as the moves and Adds since the page loaded leave them. */
let order = newHouse();

/** The values each record was given since the page loaded, by id. */
const edits = new Map<string, Values>();

/** What was added since the page loaded, with what each is in and the party that does it. */
let added: {
  id: string;
  type: AddOut["type"];
  name: string;
  in: string;
  doer?: unknown;
}[] = [];
/** The ids of the records added so far, undone or not. */
let made = 0;

/** What a test asks of the house, as `window.fakeHome`. */
export interface FakeHome {
  /** Refuses, in these words, each write that sets this value. */
  refuse: (value: string, words: string) => void;
  /** Answers each write only after this many milliseconds. */
  slow: (ms: number) => void;
  /** Another person's change, and the live event that tells of it. */
  change: (id: string, values: Values) => void;
  /** The writes sent, each as its method, its path under Home, and its body. */
  writes: { method: string; path: string; body: Record<string, unknown> }[];
}
const refused = new Map<string, string>();
let delay = 0;

/** What undoes each write, by the change it answered. */
const undoable = new Map<string, () => void>();
/** The change a write answers. */
function changed(undo: () => void): string {
  const id = `change-${undoable.size}`;
  undoable.set(id, undo);
  return id;
}

/** The rows of every list read so far, by id, to build a record from. */
const rows = new Map<string, RowOut>();

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });

/** A status the open views leave out. */
const CLOSED = new Set<ItemStatus>(["done", "dropped"]);

/** Whether a row is in a group, or in one under it. */
const inGroup = (groups: GroupOut[], row: RowOut, key: string) =>
  row.group_key === key ||
  groups.find((g) => g.key === row.group_key)?.parent_key === key;

/** The list read the URL asks for, the house's changes applied, one page of it. */
function listAnswer(kind: string, url: URL): ListResponse {
  const p = url.searchParams;
  const filters: Record<string, string[]> = {};
  for (const value of p.getAll("filter")) {
    const [key, ...rest] = value.split(":");
    filters[key] = [...(filters[key] ?? []), rest.join(":")];
  }
  const options: ListOptions = {
    projects: order.projects,
    tasks: order.tasks,
    decisions: order.decisions,
    parties: order.parties,
    places: order.places,
    view: p.get("view") ?? undefined,
    q: p.get("q"),
    sort: p.get("sort") ?? undefined,
    group: p.get("group") ?? undefined,
    filters: Object.keys(filters).length ? filters : undefined,
    scope: Object.fromEntries(
      ["project", "party", "place", "phase"].flatMap((key) => {
        const id = p.get(key);
        return id ? [[key, id]] : [];
      }),
    ),
  };
  const read = listRead(kind as ListKind, options);
  const full = house.empty ? emptyRead(read, house.empty) : read;
  const doneView = full.view === "done";
  const shown = full.rows.flatMap((row) => {
    const values = edits.get(row.id);
    if (!values) return [row];
    if (!doneView && values.status && CLOSED.has(values.status)) return [];
    return [withValues(row, values)];
  });
  const from = Number(p.get("cursor") ?? 0);
  const page = shown.slice(from, from + PAGE_SIZE);
  for (const row of page) rows.set(row.id, row);
  const next = from + PAGE_SIZE;
  return {
    ...full,
    rows: page,
    total: shown.length,
    groups: full.groups.map((g) => ({
      ...g,
      count: shown.filter((r) => inGroup(full.groups, r, g.key)).length,
    })),
    next_cursor: next < shown.length ? String(next) : null,
  };
}

const ITEM_RECORDS = {
  task: taskRecord,
  project: projectRecord,
  decision: decisionRecord,
} as const;
type ItemKind = keyof typeof ITEM_RECORDS;

/** A record built from its row, where the house has no record of it. */
function recordOfRow(row: RowOut): RecordResponse {
  const cells = row.cells ?? {};
  const own = { id: row.id, avatar: cells.title?.avatar ?? null };
  const alone = { ...own, crumbs: [], lists: [] };
  if (row.type === "party") {
    const values = partyOf(row, {});
    const { lists } = partyRecord(own, values);
    const adds = lists.filter((l) => l.adds.length > 0);
    return partyRecord({ ...alone, lists: adds }, values);
  }
  if (row.type === "place") return placeRecord(alone, placeOf(row, {}));
  const kind = row.type as ItemKind;
  const day = cells.due?.value as string | undefined;
  return ITEM_RECORDS[kind](
    {
      id: row.id,
      status: cells.status ?? null,
      flags: [],
      crumbs: [],
      lists: [],
    },
    {
      title: cells.title?.text ?? "",
      status: cells.status?.value as ItemStatus,
      notes: null,
      doer_party_id: (cells.who?.value as string) ?? null,
      waiting_on_party_id: null,
      asked_on: null,
      expect_by: null,
      lead_time_days: null,
      project: cells.project?.text ?? null,
      target: kind === "task" ? null : (day ?? null),
      dates:
        day && kind === "task"
          ? { finish: { value: day, source: "Plan" } }
          : {},
      ...edits.get(row.id),
    },
  );
}

/** The record the path names, with what was added to it since. */
function recordAnswer(path: string): Answer | undefined {
  const answer = storedAnswer(path);
  if (typeof answer !== "object") return answer;
  const mine = added.filter((a) => a.in === answer.id);
  const entries = (of: typeof added) =>
    of.map(({ id, type, name }) => ({
      link: { kind: type, id },
      title: name,
      type,
      done: false,
      status: null,
      avatar: null,
    }));
  // A party's work is a list for each project.
  const inList = (list: RecordListOut) =>
    answer.type === "party"
      ? added.filter((a) => a.doer === answer.id && a.in === list.key)
      : list.adds.length > 0
        ? mine
        : [];
  return {
    ...answer,
    lists: answer.lists.map((list) => ({
      ...list,
      entries: [...list.entries, ...entries(inList(list))],
    })),
    options: [
      ...answer.options,
      ...mine
        .filter((a) => a.type === "option")
        .map(({ id, name }) => ({
          id,
          title: name,
          status: {},
          fallback: false,
          work_words: null,
          actions: [],
        })),
    ],
  };
}

/** The record the path names: one set for it, the house's, else one from its row. */
function storedAnswer(path: string): Answer | undefined {
  const id = path.split("/").pop() ?? "";
  const set = answers.get(path);
  const task = order.tasks.find((t) => t.id === id);
  const was = newHouse().tasks.find((t) => t.id === id);
  const moved = task && task.project !== was?.project;
  const values = moved
    ? { ...edits.get(id), project: task.project }
    : edits.get(id);
  if (set !== undefined && !(values && typeof set === "object")) return set;
  const own = Object.values(RECORD_BUILDERS).find((build) => build().id === id);
  if (own) {
    // One a scenario set keeps its own lists and words.
    const kept = set && typeof set === "object" ? set : undefined;
    const build = own as typeof taskRecord;
    const read = build(
      {},
      {
        ...(kept && { title: kept.title, notes: kept.notes?.cell.text }),
        ...values,
      },
    );
    return kept
      ? {
          ...kept,
          title: read.title,
          notes: read.notes,
          status: read.status,
          fields: read.fields,
          done: read.done,
          toggle: read.toggle,
        }
      : read;
  }
  const row = rows.get(id);
  return row && recordOfRow(withValues(row, values ?? {}));
}

/** Gives a record these values; answers how to take them back. */
function give(id: string, values: Values): () => void {
  const was = edits.get(id);
  const before = order;
  const own = was?.dates ?? (id === IDS.task ? TASK.dates : {});
  edits.set(id, {
    ...was,
    ...values,
    // One date set leaves the others.
    ...(values.dates && { dates: { ...own, ...values.dates } }),
  });
  const project = order.projects.find((p) => projectId(p.title) === id);
  if (project && ("phase_id" in values || "priority" in values)) {
    order = moveInHouse(order, id, {
      group: {
        kind: "project",
        phase_id: values.phase_id ?? phaseId(project.phase),
        priority:
          "priority" in values ? (values.priority ?? null) : project.priority,
      },
    });
  }
  return () => {
    if (was) edits.set(id, was);
    else edits.delete(id);
    order = before;
  };
}

/** Adds the record the body names; answers as the create route does. */
function add(path: string, body: Record<string, unknown>) {
  const type =
    path === "/parties"
      ? "party"
      : path === "/places"
        ? "place"
        : (body.type as AddOut["type"]);
  const name = String(body.title ?? body.name);
  const { fields, parent_id, kind } = body as {
    fields?: Record<string, unknown>;
    parent_id?: string;
    kind?: string;
  };
  const wasOrder = order;
  const wasAdded = added;
  made += 1;
  const id = type === "project" ? projectId(name) : `added-${made}`;
  order = addToHouse(order, type, id, name, { ...fields, parent_id, kind });
  const within = parent_id ?? (fields?.part_of_id as string | undefined) ?? "";
  const doer = fields?.doer_party_id;
  added = [...added, { id, type, name, in: within, doer }];
  if (type === "party" || type === "place") return { id, change_id: null };
  const change_id = changed(() => {
    order = wasOrder;
    added = wasAdded;
  });
  return { id, change_id };
}

/**
 * A write: a record's values, an item's date or place, or a new record is kept, and
 * answers a change whose Undo puts it back (none for a new party or place), unless a
 * test has the house refuse it. Every other change's Undo is undone, and every other
 * write succeeds as is.
 */
async function writeAnswer(url: URL, init?: RequestInit): Promise<Response> {
  const path = url.pathname.replace("/api/v1/home", "");
  const body = JSON.parse(String(init?.body ?? "{}")) as Record<
    string,
    unknown
  >;
  fakeHome.writes.push({ method: init?.method ?? "", path, body });
  if (delay) await new Promise((done) => window.setTimeout(done, delay));
  const sent = [
    body.value,
    body.title,
    body.name,
    ...Object.values((body.changes ?? {}) as object),
  ];
  const words = sent.map((v) => refused.get(String(v))).find(Boolean);
  if (words) {
    return json(422, { error: { code: "VALIDATION_ERROR", message: words } });
  }
  const undone = path.match(/^\/changes\/([^/]+)\/undo$/);
  if (undone) {
    undoable.get(undone[1])?.();
    return json(200, { undone: true });
  }
  if (path === "/items" || path === "/parties" || path === "/places") {
    return json(201, add(path, body));
  }
  const [, id, rest, kind] =
    path.match(
      /^\/(?:items|parties|places)\/([^/]+)(?:\/(\w+)(?:\/(\w+))?)?$/,
    ) ?? [];
  if (id && rest === "reorder") {
    const was = order;
    order = moveInHouse(order, id, body as unknown as ReorderRequest);
    const change_id = changed(() => {
      order = was;
    });
    return json(200, { id, change_id });
  }
  if (id && rest === "dates") {
    const { value, source } = body as { value: string | null; source: string };
    const change_id = changed(
      give(id, { dates: { [kind]: { value, source } } }),
    );
    return json(200, { id, change_id });
  }
  if (id && !rest && init?.method === "PATCH") {
    const change_id = changed(give(id, body.changes as Values));
    return json(200, { id, change_id });
  }
  return json(200, "ok");
}

class FakeEventSource {
  static open: FakeEventSource | null = null;
  onopen = null;
  onmessage: ((event: { data: string }) => void) | null = null;
  onerror = null;
  constructor() {
    FakeEventSource.open = this;
  }
  close() {}
}

const fakeHome: FakeHome = {
  refuse: (value, words) => refused.set(value, words),
  slow: (ms) => {
    delay = ms;
  },
  change: (id, values) => {
    give(id, values);
    FakeEventSource.open?.onmessage?.({
      data: JSON.stringify({ entity: "home", kinds: [], ids: [] }),
    });
  },
  writes: [],
};

let installed = false;

/** Routes the page's `fetch` of `/api/v1/…` to the fake; Alice is signed in. */
export function installApi() {
  if (installed) return;
  installed = true;
  useIdentityStore.setState({
    currentPersonId: IDS.alice,
    currentPersonName: "Alice",
  });
  Object.assign(window, { EventSource: FakeEventSource, fakeHome });
  const real = window.fetch.bind(window);
  window.fetch = async (input, init) => {
    const url = new URL(String(input), window.location.origin);
    const path = url.pathname;
    if (!path.startsWith("/api/v1/")) return real(input, init);
    if ((init?.method ?? "GET") !== "GET") return writeAnswer(url, init);
    if (path === "/api/v1/health") {
      return json(200, {
        status: "ok",
        version: "dev",
        schema_version: "dev",
        schema_current: "dev",
        schema_ok: true,
        database_host: "fake",
        database_mode: "fake",
        chat_available: true,
      });
    }
    if (path === "/api/v1/tokens/warnings") return json(200, []);
    if (path === "/api/v1/persons/") {
      return json(200, [
        { id: IDS.alice, name: "Alice" },
        { id: IDS.bob, name: "Bob" },
      ]);
    }
    if (path.endsWith("/history")) return json(200, historyRead());
    if (path === "/api/v1/home/pickers") {
      return json(200, { ...pickersRead(), placements: placementsRead() });
    }
    if (path === "/api/v1/home/counts") {
      return json(200, countsRead(house.nothingNeeded ? 0 : 7));
    }
    if (path === "/api/v1/home/needs-you") {
      return json(200, needsRead({ empty: house.nothingNeeded }));
    }
    const list = path.match(/^\/api\/v1\/home\/([a-z_]+)$/);
    if (list && list[1] in KINDS) {
      return json(200, listAnswer(list[1], url));
    }
    const answer = recordAnswer(path);
    if (answer === "pending") return new Promise<Response>(() => {});
    if (answer === undefined || answer === 404)
      return json(404, { error: { code: "NOT_FOUND", message: "Not found" } });
    if (answer === 500)
      return json(500, { error: { code: "SERVER", message: "Down" } });
    return json(200, answer);
  };
}

/** Every kind of list read the fake answers. */
const KINDS: Record<ListKind, true> = {
  tasks: true,
  projects: true,
  decisions: true,
  parties: true,
  places: true,
  captures: true,
  review: true,
};
