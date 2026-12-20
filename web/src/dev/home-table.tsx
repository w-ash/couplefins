/**
 * Fixture scenarios for the Home table and its toolbar: the invented house's Tasks in
 * each state the table draws, in a stand-in for the Home shell at its real widths (the
 * 224 px sidebar and the 40 px chat tab).
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ListChecks } from "lucide-react";
import {
  Profiler,
  type ReactNode,
  type RefObject,
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import { useSearchParams } from "react-router";
import type { ListResponse, RowOut } from "@/api/generated/model";
import { AddDialog } from "@/components/home/AddDialog";
import { RecordWriteProvider } from "@/components/home/record/useRecordWrite";
import { ROW_TITLES, rowTitle } from "@/components/home/table/cells";
import { HomeTable } from "@/components/home/table/HomeTable";
import { TableToolbar } from "@/components/home/table/TableToolbar";
import type { TableChoices } from "@/components/home/table/useTableLayout";
import { SegmentedControl } from "@/components/SegmentedControl";
import { UndoToastProvider, useUndoToast } from "@/components/UndoToast";
import { AnnounceProvider } from "@/hooks/useAnnounce";
import { useKeepFocusIn } from "@/hooks/useKeepFocus";
import { useEditSearchParams } from "@/hooks/useSearchParam";
import { writeStored } from "@/hooks/useStoredState";
import { W } from "@/lib/home-words";
import {
  emptyRead,
  HOUSE_TASKS,
  type ListOptions,
  listRead,
  nextPage,
  type TaskSpec,
} from "@/test/home/builders";
import { installApi } from "./home-api";
import { frames, useOnMount } from "./record-fixtures";

const KIND = "tasks";
const STORED = [
  "couplefins:home:density",
  `couplefins:home:table:${KIND}`,
  `couplefins:home:folds:${KIND}`,
];

interface Setup {
  /** What the scenario's list read holds; without it the table has no read. */
  list?: ListOptions;
  /** The read has no rows, with this empty line. */
  empty?: string;
  /** The read a refetch brings after the first paint. */
  refetched?: ListResponse;
  error?: unknown;
  loadMoreError?: unknown;
  openTitle?: string;
  /** URL params the read was asked with. */
  params?: Record<string, string | string[]>;
  /** What the person stored before. */
  density?: "comfortable";
  choices?: TableChoices;
  /** A toolbar control whose menu opens. */
  menu?: "filter" | "group" | "columns";
  /** Scroll the pane to its foot. */
  toFoot?: boolean;
}

/** React's commit times of the table, for measuring a 300-row render. */
const commits: { phase: string; ms: number }[] = [];
(window as unknown as { homeTableCommits: typeof commits }).homeTableCommits =
  commits;

/** One value of a scenario's URL param. */
const paramOf = (setup: Setup, key: string) =>
  [setup.params?.[key] ?? []].flat()[0] ?? null;

/**
 * The scenario's list read, sorted and grouped as the URL asks, as the server would
 * send it; with `all`, every page.
 */
function readOf(
  setup: Setup,
  sort: string | null,
  group: string | null,
  all = false,
): ListResponse | undefined {
  if (!setup.list) return undefined;
  const read = listRead("tasks", {
    ...setup.list,
    sort: sort ?? undefined,
    group: group ?? undefined,
    pages: all ? undefined : setup.list.pages,
  });
  return setup.empty ? emptyRead(read, setup.empty) : read;
}

/** The table's box, where focus stays as HomeList keeps it when a row leaves. */
function Kept({
  heading,
  children,
}: {
  heading: RefObject<HTMLHeadingElement | null>;
  children: ReactNode;
}) {
  const box = useRef<HTMLDivElement>(null);
  useKeepFocusIn(box, heading, ROW_TITLES);
  return (
    <div ref={box} className="flex min-h-0 flex-1">
      {children}
    </div>
  );
}

/** The fixture page: a header, the toolbar, and the table, with local state for writes. */
function TablePage({ setup }: { setup: Setup }) {
  const [ready, setReady] = useState(false);
  const [params, edit] = useEditSearchParams();
  const toast = useUndoToast();
  const [read, setRead] = useState(() =>
    readOf(setup, paramOf(setup, "sort"), paramOf(setup, "group")),
  );
  const [openId, setOpenId] = useState<string | null>(
    read?.rows.find((r) => rowTitle(r) === setup.openTitle)?.id ?? null,
  );

  // A header or the Group menu changes the URL: the list is read again with it. The
  // scenario's own params land a render or more after `ready`, and change nothing.
  const sort = params.get("sort");
  const group = params.get("group");
  const asked = `${sort}|${group}`;
  const [readFor, setReadFor] = useState(
    `${paramOf(setup, "sort")}|${paramOf(setup, "group")}`,
  );
  const [placedUrl, setPlacedUrl] = useState(false);
  if (ready && !placedUrl && asked === readFor) setPlacedUrl(true);
  if (placedUrl && asked !== readFor) {
    setReadFor(asked);
    setRead(readOf(setup, sort, group));
  }
  const [loadingMore, setLoadingMore] = useState(false);
  const headingId = useId();
  const heading = useRef<HTMLHeadingElement>(null);

  // What the person stored and asked for is in place before the table first draws.
  const placed = useRef(false);
  useLayoutEffect(() => {
    if (placed.current) return;
    placed.current = true;
    for (const key of STORED) writeStored(key, null);
    if (setup.density) writeStored(STORED[0], setup.density);
    if (setup.choices) writeStored(STORED[1], setup.choices);
    edit(
      (params) => {
        for (const [key, value] of Object.entries(setup.params ?? {})) {
          params.delete(key);
          for (const v of [value].flat()) params.append(key, v);
        }
      },
      { replace: true },
    );
    setReady(true);
  }, [setup, edit]);

  // The scenario's last steps: a refetch lands, a menu opens, the pane scrolls.
  const pending = useOnMount(async () => {
    if (setup.refetched) setRead(setup.refetched);
    await frames(1);
    if (setup.menu) {
      document
        .querySelector<HTMLElement>(
          `[data-toolbar-control="${setup.menu}"] button`,
        )
        ?.click();
    }
    const pane = document.querySelector("[data-home-pane]");
    if (setup.toFoot) pane?.scrollTo({ top: pane.scrollHeight });
  });

  if (!ready) return null;
  return (
    <AnnounceProvider>
      <AddDialog>
        {pending}
        <div className="flex h-screen bg-background text-foreground">
          <div
            aria-hidden
            className="hidden w-56 shrink-0 border-r border-border bg-card md:block"
          />
          <main className="flex min-w-0 flex-1 flex-col">
            <header className="flex min-h-15 flex-wrap items-center gap-4 px-6 pt-3.5 pb-2.5">
              <h1
                id={headingId}
                ref={heading}
                tabIndex={-1}
                className="truncate text-2xl font-semibold text-foreground outline-none"
              >
                Tasks
              </h1>
              {read && (
                <SegmentedControl
                  label="Views"
                  value={read.view}
                  onChange={() => {}}
                  options={read.controls.views.map((v) => ({
                    value: v.key,
                    label: v.label,
                    count: v.count ?? undefined,
                  }))}
                />
              )}
            </header>
            <TableToolbar read={read} kind={KIND} page="tasks" />
            <Kept heading={heading}>
              <Profiler
                id="home-table"
                onRender={(_id, phase, ms) => commits.push({ phase, ms })}
              >
                <HomeTable
                  read={read}
                  kind={KIND}
                  error={setup.error}
                  onRetry={() => {}}
                  openId={openId}
                  hrefOf={(link) => `/home/${link.kind}/${link.id}`}
                  onOpen={(link) => setOpenId(link.id)}
                  onAction={(row, action) => {
                    // The row leaves the read, as a toggled task leaves the server's Open.
                    setRead(
                      (r) =>
                        r && {
                          ...r,
                          rows: r.rows.filter((x) => x.id !== row.id),
                        },
                    );
                    toast(
                      (action.key === "reopen"
                        ? W["toast.reopened"]
                        : W["toast.done"])(rowTitle(row)),
                    );
                  }}
                  emptyIcon={<ListChecks aria-hidden />}
                  labelledBy={headingId}
                  loadingMore={loadingMore}
                  loadMoreError={setup.loadMoreError}
                  onLoadMore={() => {
                    if (setup.loadMoreError || loadingMore) return;
                    const full = readOf(setup, sort, group, true);
                    if (!full) return;
                    setLoadingMore(true);
                    window.setTimeout(() => {
                      setRead((r) => r && nextPage(r, full));
                      setLoadingMore(false);
                    }, 300);
                  }}
                />
              </Profiler>
            </Kept>
          </main>
          <div
            aria-hidden
            className="hidden w-10 shrink-0 border-l border-border bg-card md:block"
          />
        </div>
      </AddDialog>
    </AnnounceProvider>
  );
}

const LONG: Record<string, string> = {
  "Book a start date":
    "Book a start date with Summit Roofing once the permit office confirms the inspection window for the second week of January",
  "Pack the books and the kitchen":
    "Pack the books, the kitchen and the hall closet into labelled boxes before the movers arrive",
  "Fix the drip under the kitchen sink":
    "Fix the drip under the kitchen sink and check the shutoff valve for corrosion while it is open",
  "Regrade the soil by the back corner":
    "Regrade the soil by the back corner so rain runs away from the foundation instead of toward it",
};

const tasks = (pick: (t: TaskSpec) => TaskSpec | null) =>
  HOUSE_TASKS.map(pick).filter((t): t is TaskSpec => t !== null);

const house = listRead("tasks");
const sorted = listRead("tasks", { sort: "due" });

/** The read after the row titled `title` changed, and the server sorts it `at` a place in its group. */
function resorted(
  read: ListResponse,
  title: string,
  at: number,
  cells: RowOut["cells"],
): ListResponse {
  const row = read.rows.find((r) => rowTitle(r) === title);
  if (!row) throw new Error(`no row ${title}`);
  const rows = read.rows.filter((r) => r !== row);
  const first = rows.findIndex((r) => r.group_key === row.group_key);
  rows.splice(first + at, 0, { ...row, cells: { ...row.cells, ...cells } });
  return { ...read, rows };
}

/** The statuses the filtered scenario shows: their words, and their filter values. */
const FILTERED = { Late: "late", Waiting: "waiting" } as const;

/** Each scenario's setup, by its name on the fixture route. */
const SETUPS: Record<string, Setup> = {
  "tasks-empty": { list: {}, empty: "No open tasks" },
  "tasks-empty-search": {
    list: { q: "skylight" },
    empty: "No matches",
    params: { q: "skylight" },
  },
  "tasks-empty-filter": {
    list: { filters: { status: ["on_hold"] } },
    empty: "No matches",
    params: { filter: "status:on_hold" },
  },
  "tasks-loading": {},
  "tasks-error": {
    error: new Error("The server did not answer"),
  },
  "tasks-refetch-error": {
    list: {},
    error: new Error("The server did not answer"),
  },
  "tasks-loadmore-error": {
    list: { size: 120, pages: 1 },
    loadMoreError: new Error("The server did not answer"),
    toFoot: true,
  },
  "tasks-one": { list: { tasks: [HOUSE_TASKS[0]] } },
  "tasks-300": { list: { size: 300, pages: 1 } },
  "tasks-long-titles": {
    list: {
      tasks: tasks((t) => ({
        ...t,
        title: LONG[t.title] ?? t.title,
        waits:
          t.waits && "party" in t.waits
            ? { ...t.waits, party: `${t.waits.party} Building and Permits` }
            : t.waits,
      })),
    },
  },
  "tasks-missing-values": {
    list: {
      tasks: tasks((t) =>
        t.project === "Dry out the basement" || t.project === "Back fence"
          ? {
              ...t,
              due: undefined,
              waits: undefined,
              place: undefined,
              who: t.who === "Bob" ? null : t.who,
            }
          : null,
      ),
    },
  },
  "tasks-folded": { list: { view: "by_date" } },
  "tasks-open-row": {
    list: {},
    openTitle: "Set up internet at the new place",
  },
  "tasks-sorted": { list: {}, params: { sort: "due" } },
  "tasks-sorted-order-changed": {
    list: {},
    params: { sort: "due" },
    // The gutters slip to Feb 10: the server sorts them later in Roof, and "Sort again" shows.
    refetched: resorted(
      sorted,
      "Clear the gutters before the crew arrives",
      4,
      { due: { text: "Feb 10" } },
    ),
  },
  "tasks-filtered": {
    list: {
      filters: { status: Object.values(FILTERED) },
      tasks: tasks((t) => (t.status[0] in FILTERED ? t : null)),
    },
    params: { filter: Object.values(FILTERED).map((v) => `status:${v}`) },
  },
  "tasks-comfortable": { list: {}, density: "comfortable" },
  "tasks-resized": {
    list: {},
    choices: { hidden: {}, widths: { waits: 320, who: 200 } },
  },
  "tasks-grouped-column": {
    list: {},
    choices: { hidden: { project: false }, widths: {} },
    menu: "columns",
  },
  "tasks-order-changed": {
    list: {},
    // Alice booked the start date: it is ready now, and the server sorts it last in Roof.
    refetched: resorted(house, "Book a start date", 6, {
      status: { text: "Ready", tone: "primary" },
      due: { text: "Jan 6" },
    }),
  },
  "tasks-menu-filter": {
    list: { filters: { status: ["waiting"] } },
    params: { filter: "status:waiting" },
    menu: "filter",
  },
  "tasks-menu-group": { list: {}, menu: "group" },
  "tasks-menu-columns": { list: {}, menu: "columns" },
};

/** The scenario the fixture route names, drawn on the fixture page. */
export function TableScenario() {
  const [params] = useSearchParams();
  const setup = SETUPS[params.get("scenario") ?? ""];
  const [client] = useState(() => {
    installApi();
    return new QueryClient();
  });
  return setup ? (
    <QueryClientProvider client={client}>
      <UndoToastProvider>
        <RecordWriteProvider>
          <TablePage setup={setup} />
        </RecordWriteProvider>
      </UndoToastProvider>
    </QueryClientProvider>
  ) : null;
}
