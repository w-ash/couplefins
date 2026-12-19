/**
 * The real Home pages in the real shell (the sidebar, the chat tab, the toast) over the
 * fake API, at the address a scenario names. Each scenario is pending until what it
 * shows has loaded.
 */
import { useEffect, useState } from "react";
import {
  createMemoryRouter,
  type InitialEntry,
  RouterProvider,
} from "react-router";
import { AppLayout } from "@/layouts/AppLayout";
import { useChatStore } from "@/lib/chat";
import { HOME_ROOT } from "@/lib/navigation";
import { HomeShell } from "@/pages/home/HomeShell";
import { IDS } from "@/test/home/record-builders";
import { house, installApi } from "./home-api";

const frame = () => new Promise(requestAnimationFrame);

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

/**
 * The shell at the last of `entries`, pending until all of `ready` show, `act` has run,
 * and two frames have passed.
 */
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
  act?: () => void;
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
  const [pending, setPending] = useState(true);
  const wanted = ready.join("\n");
  useEffect(() => {
    let live = true;
    void (async () => {
      const shown = () =>
        wanted.split("\n").every((r) => document.querySelector(r));
      while (live && !shown()) {
        await frame();
      }
      if (live) act?.();
      await frame();
      await frame();
      if (live) setPending(false);
    })();
    return () => {
      live = false;
    };
  }, [wanted, act]);
  return (
    <>
      <RouterProvider router={router} />
      {pending && <span data-scenario-pending hidden />}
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
const ROOF = `${HOME_ROOT}/projects/${IDS.project}`;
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
  const button = [...document.querySelectorAll("button")].find(
    (b) => b.textContent?.trim() === name,
  );
  button?.click();
  button?.scrollIntoView({ block: "center" });
};

/** The page at `path` under Home, opened from `from`'s page so Back reads its title. */
const from = (title: string, path: string): InitialEntry[] => [
  `${HOME_ROOT}/${path.split("/")[0]}`,
  { pathname: `${HOME_ROOT}/${path}`, state: { backTitle: title } },
];

export const PhoneTasks = () => (
  <Shell entries={[`${HOME_ROOT}/tasks`]} ready={[ROWS]} />
);
export const PhoneTasksEmpty = () => (
  <Shell
    entries={[`${HOME_ROOT}/tasks`]}
    ready={["main h2"]}
    setup={() => {
      house.empty = "No open tasks";
    }}
  />
);
export const PhoneProjects = () => (
  <Shell entries={[`${HOME_ROOT}/projects`]} ready={[ROWS]} />
);
export const PhoneNeedsYou = () => (
  <Shell entries={[`${HOME_ROOT}/needs-you`]} ready={[ROWS]} />
);
export const PhoneCaptures = () => (
  <Shell entries={[`${HOME_ROOT}/captures`]} ready={[ROWS]} />
);
export const PhoneShellMore = () => (
  <Shell entries={[`${HOME_ROOT}/tasks`]} ready={[ROWS]} act={press("More")} />
);
const TASK = from("Tasks", `tasks/${IDS.task}`);
export const PhoneRecord = () => <Shell entries={TASK} ready={["main h1"]} />;
export const PhoneRecordDetailsOpen = () => (
  <Shell entries={TASK} ready={["main h1"]} act={press("Show details")} />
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
