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

/**
 * The shell at the last of `entries`, pending until all of `ready` show and two
 * frames have passed.
 */
function Shell({
  entries,
  ready = ["table"],
  setup,
}: {
  entries: InitialEntry[];
  /** Selectors of what the scenario shows once loaded, each of them. */
  ready?: string[];
  /** Sets the house or the shell's state before the first draw. */
  setup?: () => void;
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
  const wanted = ready.join(", ");
  useEffect(() => {
    let live = true;
    void (async () => {
      const shown = () =>
        wanted.split(", ").every((r) => document.querySelector(r));
      while (live && !shown()) {
        await frame();
      }
      await frame();
      await frame();
      if (live) setPending(false);
    })();
    return () => {
      live = false;
    };
  }, [wanted]);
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
export const HomeTasksPanel = () => (
  <Shell entries={TASK_PANEL} ready={["table", "aside h2"]} />
);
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
    ready={["table td"]}
    setup={() => {
      house.nothingNeeded = true;
    }}
  />
);
const ROOF = `${HOME_ROOT}/projects/${IDS.project}`;
export const RecordPageProject = () => <Shell entries={[ROOF]} />;
export const RecordPageProjectStepOpen = () => (
  <Shell
    entries={panelOver(ROOF, `${TASKS}/${IDS.task}`)}
    ready={["table", "aside h2"]}
  />
);
export const RecordPageDecision = () => (
  <Shell entries={[`${HOME_ROOT}/decisions/${IDS.decision}`]} ready={["h1"]} />
);
export const HomeChatOpen = () => (
  <Shell
    entries={TASK_PANEL}
    ready={["table", "aside h2", "textarea"]}
    setup={() => useChatStore.setState({ isPanelOpen: true })}
  />
);
