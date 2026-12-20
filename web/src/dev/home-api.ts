/**
 * The fake API of the dev fixture route: the page's `fetch` of `/api/v1/…` answered
 * from the builders, as the server would, with no network. It holds the house's
 * changes, so a status write shows in the next reads, and answers what the shell reads
 * (the health check with chat on, the token warnings, the persons). The event stream
 * stays silent.
 */
import type {
  GroupOut,
  ItemStatus,
  ListKind,
  ListResponse,
  RecordResponse,
  RowOut,
} from "@/api/generated/model";
import { useIdentityStore } from "@/lib/identity";
import {
  countsRead,
  emptyRead,
  type ListOptions,
  listRead,
  moveInHouse,
  needsRead,
  newHouse,
  PAGE_SIZE,
  placementsRead,
} from "@/test/home/builders";
import {
  doneToggle,
  historyRead,
  IDS,
  pickersRead,
  RECORD_BUILDERS,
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

/** The house's order as the moves since the page loaded leave it. */
let order = newHouse();

/** The status each item was set to since the page loaded, by id. */
const statuses = new Map<string, ItemStatus>();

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

const DONE = { text: "Done", tone: "muted" } as const;

/** A task's row as its status since the page loaded shows it. */
function withStatus(row: RowOut, status: ItemStatus): RowOut {
  const done = status === "done";
  return {
    ...row,
    done,
    toggle: doneToggle(row.id, status),
    cells: {
      ...row.cells,
      status: done ? DONE : { text: "Ready", tone: "primary" },
    },
  };
}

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
    // The decisions are no tasks of the house.
    tasks: kind === "decisions" ? undefined : order.tasks,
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
    const status = statuses.get(row.id);
    if (!status) return [row];
    if (!doneView && CLOSED.has(status)) return [];
    return [withStatus(row, status)];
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

/** A task's record built from its row, where the house has no record of it. */
function recordOfRow(row: RowOut): RecordResponse {
  const cells = row.cells ?? {};
  return taskRecord({
    id: row.id,
    title: cells.title?.text ?? "",
    status: cells.status ?? null,
    flags: [],
    done: !!row.done,
    toggle: row.toggle ?? null,
    crumbs: [],
    fields: taskRecord()
      .fields.filter((f) => f.key === "who")
      .map((f) => ({ ...f, cell: cells.who ?? {} })),
    notes: null,
    lists: [],
  });
}

/** The record the path names: one set for it, the house's, else one from its row. */
function recordAnswer(path: string): Answer | undefined {
  const set = answers.get(path);
  if (set !== undefined) return set;
  const id = path.split("/").pop() ?? "";
  const own = Object.values(RECORD_BUILDERS)
    .map((build) => build())
    .find((r) => r.id === id);
  const row = rows.get(id);
  const record = own ?? (row && recordOfRow(row));
  const status = statuses.get(id);
  if (!record || !status) return record;
  const done = status === "done";
  return {
    ...record,
    done,
    status: done ? DONE : record.status,
    toggle: doneToggle(id, status),
  };
}

/**
 * A write: a status set on an item is kept, and so is its place; each answers a change
 * whose Undo puts it back. Every other change's Undo is undone, and every other write
 * succeeds as is.
 */
async function writeAnswer(url: URL, init?: RequestInit): Promise<Response> {
  const undone = url.pathname.match(/\/home\/changes\/([^/]+)\/undo$/);
  if (undone) {
    undoable.get(undone[1])?.();
    return json(200, { undone: true });
  }
  const moved = url.pathname.match(/\/home\/items\/([^/]+)\/reorder$/);
  if (moved) {
    const was = order;
    order = moveInHouse(order, moved[1], JSON.parse(String(init?.body)));
    const change_id = changed(() => {
      order = was;
    });
    return json(200, { change_id });
  }
  const item = url.pathname.match(/\/home\/items\/([^/]+)$/);
  if (item && init?.method === "PATCH") {
    const id = item[1];
    const body = JSON.parse(String(init.body ?? "{}")) as {
      changes?: { status?: ItemStatus };
      expect?: { status?: ItemStatus };
    };
    const change_id = changed(() =>
      statuses.set(id, body.expect?.status ?? "open"),
    );
    if (body.changes?.status) statuses.set(id, body.changes.status);
    return json(200, { id, change_id });
  }
  return json(200, "ok");
}

class SilentEventSource {
  onopen = null;
  onmessage = null;
  onerror = null;
  close() {}
}

let installed = false;

/** Routes the page's `fetch` of `/api/v1/…` to the fake; Alice is signed in. */
export function installApi() {
  if (installed) return;
  installed = true;
  useIdentityStore.setState({
    currentPersonId: IDS.alice,
    currentPersonName: "Alice",
  });
  (window as unknown as { EventSource: unknown }).EventSource =
    SilentEventSource;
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
