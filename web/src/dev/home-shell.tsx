/**
 * The real Home pages in the real shell (the sidebar, the chat tab, the toast) over the
 * fake API, at the address a scenario names. Each scenario is pending until what it
 * shows has loaded.
 */
import { useState } from "react";
import {
  createMemoryRouter,
  type InitialEntry,
  RouterProvider,
} from "react-router";
import { rowTitle } from "@/components/home/table/cells";
import { writeStored } from "@/hooks/useStoredState";
import { AppLayout } from "@/layouts/AppLayout";
import { useChatStore } from "@/lib/chat";
import { HOME_ROOT } from "@/lib/navigation";
import { HomeShell } from "@/pages/home/HomeShell";
import { listRead } from "@/test/home/builders";
import { IDS } from "@/test/home/items";
import { house, installApi } from "./home-api";
import { buttonNamed, frames, useOnMount } from "./record-fixtures";

/** `path`'s record open in the panel over the list at `list`. */
function panelOver(list: string, path: string): InitialEntry[] {
  const [pathname, search = ""] = list.split("?");
  const background = {
    pathname,
    search: search && `?${search}`,
    hash: "",
    state: null,
    key: "list",
  };
  return [list, { pathname: path, state: { background, depth: 0 } }];
}

/** A list's rows, in the table or on the phone. */
const ROWS = "[data-row-id]";
/** A record the phone shows full screen, loaded. */
const PHONE_RECORD = 'main:has([aria-label^="Back to"]) h1';
/**
 * A record open in the panel, loaded with the list under it; the phone shows the
 * record alone, full screen.
 */
const OPEN = [`${ROWS}, ${PHONE_RECORD}`, `aside h2, ${PHONE_RECORD}`];

/** The shell at the last of `entries`, pending until all of `ready` show and `act` has run. */
function Shell({
  entries,
  ready = [ROWS],
  setup,
  act,
}: {
  entries: InitialEntry[];
  /** Selectors of what the scenario shows once loaded, each of them; a list of selectors is any one. */
  ready?: string[];
  /** Sets the house or the shell's state before the first draw. */
  setup?: () => void;
  /** What the person does once it has loaded, as a press. */
  act?: () => unknown;
}) {
  const [router] = useState(() => {
    installApi();
    setup?.();
    return createMemoryRouter(
      [
        {
          element: <AppLayout />,
          children: [{ path: "home/*", element: <HomeShell /> }],
        },
      ],
      { initialEntries: entries, initialIndex: entries.length - 1 },
    );
  });
  const pending = useOnMount(async () => {
    while (!ready.every((r) => document.querySelector(r))) await frames(1);
    await act?.();
  });
  return (
    <>
      <RouterProvider router={router} />
      {pending}
    </>
  );
}

const TASKS = `${HOME_ROOT}/tasks`;
const TASK_PANEL = panelOver(TASKS, `${TASKS}/${IDS.task}`);
/** The page at `path` under Home. */
const page = (path: string) => () => (
  <Shell entries={[`${HOME_ROOT}/${path}`]} />
);

export const HomeTasks = page("tasks");
export const HomeTasksPanel = () => <Shell entries={TASK_PANEL} ready={OPEN} />;
export const HomeProjects = page("projects");
/**
 * Presses the first of `names`, then each next once it shows; one the layout does not
 * have ends it.
 */
const pressEach =
  (...names: string[]) =>
  async () => {
    for (const name of names) {
      const button = [
        ...document.querySelectorAll<HTMLElement>(
          "main button, aside button, [role=menuitem]",
        ),
      ].find(
        (b) => b.ariaLabel === name || b.textContent?.trim().startsWith(name),
      );
      if (!button) return;
      button.click();
      await frames(3);
    }
  };
const projectsPage =
  (act: () => unknown, search = "") =>
  () => <Shell entries={[`${HOME_ROOT}/projects${search}`]} act={act} />;
export const ProjectsMenu = projectsPage(pressEach("Move Roof"));
export const ProjectsMoveTo = projectsPage(pressEach("Move Roof", "Move to…"));
export const ProjectsToastMove = projectsPage(async () => {
  await pressEach("Move Roof", "Move down")();
  while (!buttonNamed("Undo")) await frames(1);
});
/** Sorted, with Roof's row hovered, so its grip shows. */
export const ProjectsSorted = projectsPage(() => {
  const row = document.querySelector<HTMLElement>(
    `tr[data-row-id="${IDS.project}"]`,
  );
  if (row) row.dataset.shotHover = "";
}, "?sort=due");
/** The id of the project titled `title`. */
const projectNamed = (title: string) =>
  listRead("projects").rows.find((r) => rowTitle(r) === title)?.id ?? "";
/** The control named `name` in the table, as a selector; the phone's list has no steps. */
const named = (name: string) =>
  `tr [aria-label="${name}"], ul:has(> li[data-row-id])`;
const expanded = (act?: () => unknown) => () => (
  <Shell
    entries={[`${HOME_ROOT}/projects`]}
    ready={[
      named("Mark done: Book a start date"),
      named("Mark done: Measure for the new counters"),
    ]}
    setup={() =>
      writeStored(
        "couplefins:home:expanded:projects",
        ["Roof", "Kitchen"].map(projectNamed),
      )
    }
    act={act}
  />
);
export const ProjectsExpanded = expanded();
export const HomeDecisions = page("decisions");
export const HomePeople = page("people");
export const HomePlaces = page("places");
export const HomeCaptures = page("captures");
export const HomeReview = page("review");
export const HomeNeedsYou = page("needs-you");
export const HomeNeedsYouEmpty = () => (
  <Shell
    entries={[`${HOME_ROOT}/needs-you`]}
    ready={["main h2"]}
    setup={() => {
      house.nothingNeeded = true;
    }}
  />
);

// -- Fields being edited; a layout without the field draws its page at rest --

/** The task these edit in the table: in the middle of the first screen, with a date. */
const GUTTERS = "Clear the gutters before the crew arrives";
/** A task with no date. */
const ATTIC = "Insulate the attic while the roof is open";
const editing = (act: () => unknown) => () => (
  <Shell entries={[TASKS]} act={act} />
);
export const EditStatus = editing(pressEach(`Change Status: ${GUTTERS}`));
export const EditWho = editing(pressEach(`Change Who: ${GUTTERS}`));
export const EditDate = editing(pressEach(`Change Due: ${ATTIC}`));
/** A day picked, so the why is asked. */
export const EditDateWhy = editing(async () => {
  await pressEach(`Change Due: ${GUTTERS}`)();
  document
    .querySelector<HTMLElement>('[role=dialog] [data-day="2026-12-22"] button')
    ?.click();
});
/** Types at the end of the first field named `name`. */
const typeIn = (name: string, words: string) => () => {
  const field = document.querySelector<HTMLTextAreaElement | HTMLInputElement>(
    `:is(textarea, input)[aria-label="${name}"]`,
  );
  if (!field) return;
  field.focus({ preventScroll: true });
  field.setSelectionRange(field.value.length, field.value.length);
  document.execCommand("insertText", false, words);
};
/** The same, with the field then in the middle of the view. */
const typeInView = (name: string, words: string) => () => {
  typeIn(name, words)();
  document.activeElement?.scrollIntoView({ block: "center" });
};
const TITLE = "Book a start date";
const inPanel = (act: () => unknown) => () => (
  <Shell entries={TASK_PANEL} ready={OPEN} act={act} />
);
export const PanelEditTitle = inPanel(
  typeIn(`Rename: ${TITLE}`, " with the crew"),
);
export const PanelEditNotes = inPanel(
  typeIn(`Change Notes: ${TITLE}`, " Waiting on their reply."),
);
export const PanelDetails = inPanel(pressEach("Show details"));
const ROOF = `${HOME_ROOT}/projects/${IDS.project}`;
export const PageEdit = () => (
  <Shell entries={[ROOF]} act={pressEach("Change Priority: Roof")} />
);
const NEW_TASK = "Order the drip edge";
/** A firm open in the panel over the list, its trade being typed. */
export const PeopleEdit = () => (
  <Shell
    entries={panelOver(
      `${HOME_ROOT}/people`,
      `${HOME_ROOT}/people/${IDS.firm}`,
    )}
    ready={OPEN}
    act={typeIn("Change Trade: Summit Roofing", " and gutters")}
  />
);
export const TasksAdd = editing(typeIn("Add task", NEW_TASK));
export const ProjectsAddSteps = expanded(
  typeIn("Add decision", "Which gutters?"),
);
export const PanelAdd = () => (
  <Shell
    entries={panelOver(`${HOME_ROOT}/projects`, ROOF)}
    ready={OPEN}
    act={typeInView("Add task", NEW_TASK)}
  />
);
/** A list in one group asks for the project. */
export const AddDialog = () => (
  <Shell entries={[`${TASKS}?group=none`]} act={pressEach("Add task")} />
);
export const RecordPageProject = () => <Shell entries={[ROOF]} />;
export const RecordPageProjectStepOpen = () => (
  <Shell entries={panelOver(ROOF, `${TASKS}/${IDS.task}`)} ready={OPEN} />
);
export const RecordPageDecision = () => (
  <Shell entries={[`${HOME_ROOT}/decisions/${IDS.decision}`]} ready={["h1"]} />
);
export const HomeChatOpen = () => (
  <Shell
    entries={TASK_PANEL}
    ready={[...OPEN, "textarea"]}
    setup={() => useChatStore.setState({ isPanelOpen: true })}
  />
);

// -- The phone's scenarios; at a laptop's width each draws the laptop's page --

/**
 * Presses the phone's button named `name` and brings it to the middle of the view;
 * nothing where the phone's layout is not shown.
 */
const press = (name: string) => () => {
  if (!window.matchMedia("(max-width: 767px)").matches) return;
  const button = buttonNamed(name);
  button?.click();
  button?.scrollIntoView({ block: "center" });
};

/** The page at `path` under Home, opened from `from`'s page so Back reads its title. */
const from = (title: string, path: string): InitialEntry[] => [
  `${HOME_ROOT}/${path.split("/")[0]}`,
  { pathname: `${HOME_ROOT}/${path}`, state: { backTitle: title } },
];

export const PhoneTasks = page("tasks");
export const PhoneTasksEmpty = () => (
  <Shell
    entries={[TASKS]}
    ready={["main h2"]}
    setup={() => {
      house.empty = "No open tasks";
    }}
  />
);
export const PhoneProjects = page("projects");
export const PhoneMove = ProjectsMenu;
export const PhoneNeedsYou = page("needs-you");
export const PhoneCaptures = page("captures");
export const PhoneShellMore = () => (
  <Shell entries={[TASKS]} act={press("More")} />
);
const TASK = from("Tasks", `tasks/${IDS.task}`);
export const PhoneRecord = () => <Shell entries={TASK} ready={["main h1"]} />;
export const PhoneRecordDetailsOpen = () => (
  <Shell entries={TASK} ready={["main h1"]} act={press("Show details")} />
);
export const PhoneEditDate = () => (
  <Shell
    entries={TASK}
    ready={["main h1"]}
    act={pressEach(`Change Due: ${TITLE}`)}
  />
);
export const PhoneEditTitle = () => (
  <Shell
    entries={TASK}
    ready={["main h1"]}
    act={typeIn(`Rename: ${TITLE}`, " with the crew")}
  />
);
export const PhoneRecordDecision = () => (
  <Shell
    entries={from("Decisions", `decisions/${IDS.decision}`)}
    ready={["main h1"]}
  />
);
export const PhoneRecordProject = () => (
  <Shell
    entries={from("Projects", `projects/${IDS.project}`)}
    ready={["main h1", ROWS]}
  />
);
export const PhoneRecordParty = () => (
  <Shell
    entries={from("People and firms", `people/${IDS.firm}`)}
    ready={["main h1"]}
  />
);
/** The first group's Add row, in the middle of the view. */
export const PhoneAdd = () => (
  <Shell entries={[TASKS]} act={typeInView("Add task", NEW_TASK)} />
);
