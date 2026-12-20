import { QueryClientProvider } from "@tanstack/react-query";
import {
  act,
  fireEvent,
  render,
  renderHook,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { HttpResponse, http } from "msw";
import type { ReactNode } from "react";
import {
  createMemoryRouter,
  type Location,
  MemoryRouter,
  RouterProvider,
} from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ListKind } from "@/api/generated/model";
import { Sidebar } from "@/components/Sidebar";
import { UndoToastProvider } from "@/components/UndoToast";
import { useHomeList } from "@/hooks/useHomeList";
import { useRealtimeSync } from "@/hooks/useRealtimeSync";
import { invalidateEntity } from "@/lib/query-keys";
import { countsRead, listRead, needsRead } from "@/test/home/builders";
import { IDS } from "@/test/home/items";
import { pickersRead, taskRecord } from "@/test/home/record-builders";
import { server } from "@/test/server";
import { createTestQueryClient } from "@/test/test-utils";
import { HomeShell } from "./HomeShell";
import { needsList } from "./NeedsYouPage";

const handlers: ((data: Record<string, unknown>) => void)[] = [];
vi.mock("@/lib/event-source", () => ({
  subscribe: (handler: (data: Record<string, unknown>) => void) => {
    handlers.push(handler);
    return () => {
      handlers.splice(handlers.indexOf(handler), 1);
    };
  },
}));

const layout = vi.hoisted(() => ({ phone: false }));
vi.mock("@/hooks/useIsMobile", () => ({ useIsMobile: () => layout.phone }));
afterEach(() => {
  layout.phone = false;
});

// jsdom has no scrolling; a change of what the list shows scrolls its pane to the top.
Element.prototype.scrollTo ??= () => {};

/** How many times each read was asked for, by its path. */
function serve() {
  const asked = new Map<string, number>();
  const count = (path: string) => asked.set(path, (asked.get(path) ?? 0) + 1);
  server.use(
    http.get("/api/v1/home/counts", () => {
      count("counts");
      return HttpResponse.json(countsRead());
    }),
    http.get("/api/v1/home/pickers", () => HttpResponse.json(pickersRead())),
    http.get("/api/v1/persons/", () => HttpResponse.json([])),
    http.get("/api/v1/home/tasks", ({ request }) => {
      count("tasks");
      const url = new URL(request.url);
      return HttpResponse.json(
        listRead("tasks", {
          sort: url.searchParams.get("sort") ?? undefined,
          view: url.searchParams.get("view") ?? undefined,
        }),
      );
    }),
    http.get("/api/v1/home/tasks/:id", () => {
      count("record");
      return HttpResponse.json(taskRecord());
    }),
    http.get("/api/v1/home/needs-you", () => HttpResponse.json(needsRead())),
    http.get("/api/v1/home/:kind", ({ params }) =>
      HttpResponse.json(listRead(params.kind as ListKind)),
    ),
  );
  return asked;
}

/** The Home page at `path`, its reads served from the builders. */
function renderAt(path: string) {
  serve();
  const client = createTestQueryClient();
  const router = createMemoryRouter(
    [
      {
        path: "home/*",
        element: (
          <UndoToastProvider>
            {/* As in AppLayout: the phone's one scroller. */}
            <main id="main-content">
              <HomeShell />
            </main>
          </UndoToastProvider>
        ),
      },
    ],
    { initialEntries: [path] },
  );
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return router;
}

/** The row of the table whose title is `title`. */
const rowOf = async (title: string) =>
  (await screen.findByText(title)).closest("tr") as HTMLElement;

/** The live sync the shell runs. */
function Sync() {
  useRealtimeSync();
  return null;
}

/** The Tasks page under `search`, with the house's task open in the panel. */
function renderPanel(search: string, extra?: ReactNode) {
  const client = createTestQueryClient();
  const background = {
    pathname: "/home/tasks",
    search,
    hash: "",
    state: null,
    key: "list",
  };
  const router = createMemoryRouter(
    [
      {
        path: "home/*",
        element: (
          <UndoToastProvider>
            <HomeShell />
            {extra}
          </UndoToastProvider>
        ),
      },
    ],
    {
      initialEntries: [
        {
          pathname: `/home/tasks/${IDS.task}`,
          state: { background, depth: 0 },
        },
      ],
    },
  );
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return { router, client };
}

const panelTitle = () =>
  within(screen.getByRole("complementary", { name: "Details" })).findByRole(
    "heading",
    { level: 2, name: "Book a start date" },
  );

describe("HomeShell", () => {
  it("a list under an open panel keeps its params and the panel", async () => {
    serve();
    const { router } = renderPanel("?view=mine");
    await panelTitle();
    fireEvent.click(await screen.findByRole("button", { name: "Due" }));
    await screen.findByText(/Sorted by Due ·/);
    const location = router.state.location;
    expect(location.pathname).toBe(`/home/tasks/${IDS.task}`);
    const background = (location.state as { background: Location }).background;
    expect(new URLSearchParams(background.search).toString()).toBe(
      "view=mine&sort=due",
    );
    await panelTitle();
  });

  it("a row's circle and the panel's circle send one write for their one record", async () => {
    serve();
    const sent: string[] = [];
    server.use(
      http.patch("/api/v1/home/items/:id", async ({ params }) => {
        sent.push(String(params.id));
        await new Promise(() => {});
      }),
    );
    renderPanel("");
    await panelTitle();
    const name = "Mark done: Book a start date";
    const panel = screen.getByRole("complementary", { name: "Details" });
    const row = (await screen.findAllByRole("button", { name })).find(
      (b) => !panel.contains(b),
    ) as HTMLElement;
    fireEvent.click(row);
    await waitFor(() => expect(sent).toEqual([IDS.task]));
    fireEvent.click(within(panel).getByRole("button", { name }));
    await act(async () => {});
    expect(sent).toEqual([IDS.task]);
  });

  it("a home event refetches the list, the counts and an open record once", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const asked = serve();
      renderPanel(
        "",
        <>
          <Sync />
          <Sidebar />
        </>,
      );
      await panelTitle();
      await screen.findAllByRole("row");
      await waitFor(() => expect(asked.get("counts")).toBe(1));
      const before = new Map(asked);
      act(() => {
        for (const handler of handlers) {
          handler({ entity: "home", kinds: ["item"], ids: [IDS.task] });
          handler({ entity: "home", kinds: ["item"], ids: [IDS.task] });
        }
      });
      await act(() => vi.advanceTimersByTimeAsync(400));
      await waitFor(() =>
        expect(asked.get("record")).toBe((before.get("record") ?? 0) + 1),
      );
      expect(asked.get("tasks")).toBe((before.get("tasks") ?? 0) + 1);
      expect(asked.get("counts")).toBe(2);
    } finally {
      vi.useRealTimers();
    }
  });
});

describe("row actions and Add", () => {
  it("an Add row opens the add form with its group's words", async () => {
    renderAt("/home/tasks");
    const [add] = await screen.findAllByRole("button", { name: "Add task" });
    fireEvent.click(add);
    const dialog = await screen.findByRole("dialog", { name: "Add task" });
    expect(await within(dialog).findByLabelText("Title")).toBeInTheDocument();
  });

  it("a party's Add row starts the form at its group's kind", async () => {
    renderAt("/home/people");
    fireEvent.click(await screen.findByRole("button", { name: "Add person" }));
    const dialog = await screen.findByRole("dialog", { name: "Add person" });
    expect(await within(dialog).findByLabelText("Kind")).toHaveValue("person");
  });

  it("File on a capture opens its form, with its words", async () => {
    renderAt("/home/captures");
    const row = await rowOf("Ask Summit if they haul away the old shingles");
    fireEvent.click(
      within(row).getByRole("button", {
        name: "File: Ask Summit if they haul away the old shingles",
      }),
    );
    const dialog = await screen.findByRole("dialog", { name: "File" });
    expect(within(dialog).getByLabelText("File as")).toBeInTheDocument();
  });

  it("Dismiss on a capture says it was dismissed", async () => {
    const text = "Ask Summit if they haul away the old shingles";
    server.use(
      http.post("/api/v1/home/captures/:id/dismiss", () =>
        HttpResponse.json({}),
      ),
    );
    renderAt("/home/captures");
    fireEvent.click(
      within(await rowOf(text)).getByRole("button", {
        name: `Dismiss: ${text}`,
      }),
    );
    const dialog = await screen.findByRole("dialog", { name: "Dismiss" });
    fireEvent.change(within(dialog).getByLabelText("Reason (needed)"), {
      target: { value: "Asked already" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Dismiss" }));
    await screen.findByText(`${text}: dismissed`);
  });

  it("a row's action that takes its row away leaves focus on the nearest row's title", async () => {
    const text = "Ask Summit if they haul away the old shingles";
    let dismissed = false;
    renderAt("/home/captures");
    server.use(
      http.post("/api/v1/home/captures/:id/dismiss", () => {
        dismissed = true;
        return HttpResponse.json({});
      }),
      http.get("/api/v1/home/captures", () => {
        const read = listRead("captures");
        if (!dismissed) return HttpResponse.json(read);
        const kept = read.rows.filter((r) => r.cells?.title?.text !== text);
        return HttpResponse.json({ ...read, rows: kept });
      }),
    );
    const gone = await rowOf(text);
    const titles = [...document.querySelectorAll("tr [data-row-title]")];
    const at = titles.findIndex((t) => gone.contains(t));
    // The next row's title, else the previous row's.
    const next = titles[at + 1] ?? titles[at - 1];
    expect(next).toBeDefined();
    const button = within(gone).getByRole("button", {
      name: `Dismiss: ${text}`,
    });
    button.focus();
    fireEvent.click(button);
    const dialog = await screen.findByRole("dialog", { name: "Dismiss" });
    fireEvent.change(within(dialog).getByLabelText("Reason (needed)"), {
      target: { value: "Asked already" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Dismiss" }));
    await screen.findByText(`${text}: dismissed`);
    expect(screen.queryByText(text)).toBeNull();
    await waitFor(() =>
      expect(document.activeElement).toHaveTextContent(next.textContent ?? ""),
    );
    expect(document.activeElement?.matches("[data-row-title]")).toBe(true);
  });

  it("Undo on an agent change says what happened, with no Undo", async () => {
    let undone = "";
    server.use(
      http.post("/api/v1/home/changes/:id/undo", ({ params }) => {
        undone = String(params.id);
        return HttpResponse.json({ undone: true });
      }),
    );
    renderAt("/home/review");
    const row = await rowOf("Book movers");
    fireEvent.click(
      within(row).getByRole("button", { name: "Undo: Book movers" }),
    );
    await screen.findByText("Book movers: undone");
    expect(undone).toBe(row.dataset.rowId);
    expect(screen.queryByRole("button", { name: "Undo" })).toBeNull();
  });

  it("a run's row opens Agent changes with its group unfolded, once: the entry keeps no reveal for Back or a reload", async () => {
    const router = renderAt("/home/needs-you");
    fireEvent.click(await screen.findByText("Sort the tracker into phases"));
    await waitFor(() =>
      expect(router.state.location.pathname).toBe("/home/review"),
    );
    const fold = await screen.findByRole("button", {
      name: /^Sort the tracker into phases, 1/,
    });
    await waitFor(() => expect(fold).toHaveAttribute("aria-expanded", "true"));
    expect(router.state.location.state).toEqual({ reveal: undefined });
  });
});

describe("a Home path", () => {
  it("that names no record shows Not found, not a blank page", async () => {
    renderAt("/home/needs-you/x");
    expect(
      await screen.findByRole("heading", { name: "Not found" }),
    ).toBeVisible();
  });
});

describe("on the phone", () => {
  it("/home lands on Projects", async () => {
    layout.phone = true;
    const router = renderAt("/home");
    await screen.findByRole("heading", { level: 1, name: "Projects" });
    expect(router.state.location.pathname).toBe("/home/projects");
  });

  it("Needs you lists To do and To decide, then Also with a row per other section", async () => {
    layout.phone = true;
    renderAt("/home/needs-you");
    expect(await screen.findByRole("list", { name: "To do" })).toBeVisible();
    expect(screen.getByRole("list", { name: "To decide" })).toBeVisible();
    expect(screen.queryByRole("list", { name: "Inbox" })).toBeNull();
    expect(screen.getByRole("heading", { name: "Also" })).toBeVisible();
    expect(screen.getByRole("link", { name: /^Inbox ?1$/ })).toHaveAttribute(
      "href",
      "/home/captures",
    );
    expect(
      screen.getByRole("link", { name: /^Agent changes ?7$/ }),
    ).toHaveAttribute("href", "/home/review");
  });

  it("a row opens its record's page, with no list under it, and Back reads the list with focus on its heading", async () => {
    layout.phone = true;
    const router = renderAt("/home/tasks");
    const title = await screen.findByText("Book a start date", {
      selector: ".line-clamp-2",
    });
    fireEvent.click(title);
    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "Book a start date",
      }),
    ).toBeVisible();
    expect(router.state.location.pathname).toBe(`/home/tasks/${IDS.task}`);
    expect(screen.queryByRole("complementary", { name: "Details" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Back to Tasks" }));
    const heading = await screen.findByRole("heading", {
      level: 1,
      name: "Tasks",
    });
    expect(heading).toBeVisible();
    expect(heading).toHaveFocus();
  });
});

describe("needsList", () => {
  it("makes each section a group of its own rows, keyed by the section", () => {
    const read = needsList(needsRead());
    expect(read.groups.map((g) => [g.key, g.label, g.count])).toEqual([
      ["to_do", "To do", 4],
      ["to_decide", "To decide", 2],
      ["captures_to_file", "Inbox", 1],
      ["agent_changes", "Agent changes", 7],
    ]);
    expect(new Set(read.rows.map((r) => r.group_key))).toEqual(
      new Set(read.groups.map((g) => g.key)),
    );
    expect(read.groups.every((g) => g.add_label === null)).toBe(true);
  });
});

describe("useHomeList", () => {
  it("a refetch keeps every loaded page", async () => {
    const full = listRead("tasks", { size: 250 });
    server.use(
      http.get("/api/v1/home/tasks", ({ request }) => {
        const from = Number(
          new URL(request.url).searchParams.get("cursor") ?? 0,
        );
        const rows = full.rows.slice(from, from + 100);
        return HttpResponse.json({
          ...full,
          rows,
          next_cursor:
            from + 100 < full.rows.length ? String(from + 100) : null,
        });
      }),
    );
    const client = createTestQueryClient();
    const { result } = renderHook(() => useHomeList("tasks"), {
      wrapper: ({ children }) => (
        <QueryClientProvider client={client}>
          <MemoryRouter>{children}</MemoryRouter>
        </QueryClientProvider>
      ),
    });
    await waitFor(() => expect(result.current.read?.rows).toHaveLength(100));
    act(() => result.current.loadMore());
    await waitFor(() => expect(result.current.read?.rows).toHaveLength(200));
    await act(() => invalidateEntity(client, "home"));
    expect(result.current.read?.rows).toHaveLength(200);
    expect(result.current.read?.next_cursor).toBe("200");
  });
});
