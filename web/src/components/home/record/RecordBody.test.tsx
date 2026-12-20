import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { HttpResponse, http } from "msw";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import type { RecordResponse } from "@/api/generated/model";
import { UndoToastProvider } from "@/components/UndoToast";
import { invalidateEntity } from "@/lib/query-keys";
import { IDS, type ItemValues } from "@/test/home/items";
import {
  answers,
  decisionRecord,
  partyRecord,
  pickersRead,
  placeRecord,
  projectRecord,
  statusAction,
  taskRecord,
} from "@/test/home/record-builders";
import { server } from "@/test/server";
import { RecordPanel } from "./RecordPanel";
import { linkOf, recordKey } from "./record";
import { RecordWriteProvider } from "./useRecordWrite";

/** What a status write answers: the item, and the change its Undo names. */
const saved = () => HttpResponse.json({ id: IDS.task, change_id: "change-1" });
const UNDO = "/api/v1/home/changes/change-1/undo";

/** The writes the panel sent, as method and path. */
let sent: string[] = [];

/**
 * Serves `read()` as the record read, which a test changes as the server would, and
 * answers each write with `write`, or as saved. A write is answered once `hold` settles.
 */
function setup(
  read: () => RecordResponse,
  {
    write,
    onWrite,
    hold,
  }: {
    write?: () => Response;
    onWrite?: (path: string) => void;
    hold?: Promise<void>;
  } = {},
) {
  sent = [];
  server.use(
    http.get("/api/v1/home/pickers", () => HttpResponse.json(pickersRead())),
    http.get("/api/v1/home/:kind/:id", () => HttpResponse.json(read())),
    http.all("/api/v1/home/*", async ({ request }) => {
      const path = new URL(request.url).pathname;
      sent.push(`${request.method} ${path}`);
      await hold;
      if (write) return write();
      onWrite?.(path);
      return path === UNDO ? HttpResponse.json({ undone: true }) : saved();
    }),
  );
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: Infinity } },
  });
  const record = read();
  const view = (shown: RecordResponse) => (
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/home/tasks"]}>
        <UndoToastProvider>
          <RecordWriteProvider>
            <RecordPanel
              link={linkOf(shown)}
              onClose={() => {}}
              onOpen={() => {}}
            />
          </RecordWriteProvider>
        </UndoToastProvider>
      </MemoryRouter>
    </QueryClientProvider>
  );
  client.setQueryData(recordKey(linkOf(record)), record);
  const rendered = render(view(record));
  return {
    refetch: () => act(() => invalidateEntity(client, "home")),
    swap: (other: RecordResponse) => {
      client.setQueryData(recordKey(linkOf(other)), other);
      rendered.rerender(view(other));
    },
  };
}

/** The task as the server has it, done or open: its status words and a list row change with it. */
function taskAs(done: boolean) {
  const task = taskRecord();
  return taskRecord({
    done,
    toggle: done
      ? statusAction("reopen", "Reopen", IDS.task, "open", "done")
      : task.toggle,
    status: done
      ? { text: "Done", tone: "muted" }
      : (task.status as RecordResponse["status"]),
    lists: task.lists.map((list) =>
      list.key === "blocks"
        ? {
            ...list,
            entries: list.entries.map((e, i) =>
              i === 0
                ? {
                    ...e,
                    status: done
                      ? { text: "Ready", tone: "primary" }
                      : e.status,
                  }
                : e,
            ),
          }
        : list,
    ),
  });
}

const toast = () =>
  screen.getAllByRole("status").find((el) => el.tagName === "P") as Element;

async function openAction(name: string) {
  fireEvent.click(screen.getByRole("button", { name: /^More/ }));
  fireEvent.click(
    within(await screen.findByRole("menu")).getByRole("menuitem", { name }),
  );
  return screen.findByRole("dialog", { name });
}

describe("RecordBody", () => {
  it("shows Done and its Undo as the server then has them: circle, status and list row", async () => {
    let done = false;
    setup(() => taskAs(done), {
      onWrite: (path) => {
        done = path !== UNDO;
      },
    });
    const title = taskRecord().title;
    const circle = screen.getByRole("button", { name: `Mark done: ${title}` });
    fireEvent.click(circle);
    expect(circle).toHaveAttribute("aria-busy", "true");
    await waitFor(() => expect(toast()).toHaveTextContent(`${title}: done`));
    expect(
      await screen.findByRole("button", { name: `Reopen: ${title}` }),
    ).toBeVisible();
    const panel = screen.getByRole("complementary");
    // The status reads Done beside the done entry of Comes after.
    expect(within(panel).getAllByText("Done")).toHaveLength(2);
    expect(within(panel).getByText("Ready")).toBeVisible();
    expect(sent).toEqual([`PATCH /api/v1/home/items/${IDS.task}`]);
    expect(document.activeElement).not.toBe(
      screen.getByRole("button", { name: "Undo" }),
    );

    await act(async () => {
      fireEvent.keyDown(window, { key: "z", ctrlKey: true });
    });
    await waitFor(() => expect(toast()).toHaveTextContent(`${title}: undone`));
    expect(
      await screen.findByRole("button", { name: `Mark done: ${title}` }),
    ).toBeVisible();
    expect(within(panel).getByText("Late")).toBeVisible();
    expect(within(panel).queryByText("Ready")).toBeNull();
    expect(sent).toEqual([
      `PATCH /api/v1/home/items/${IDS.task}`,
      `POST ${UNDO}`,
    ]);
  });

  it("leaves the screen as the server has it after a refusal, with no Undo", async () => {
    setup(() => taskAs(false), {
      write: () =>
        HttpResponse.json(
          { error: { code: "REFUSED", message: "Its steps are not done yet" } },
          { status: 422 },
        ),
    });
    const title = taskRecord().title;
    fireEvent.click(
      screen.getByRole("button", { name: `Mark done: ${title}` }),
    );
    await waitFor(() =>
      expect(toast()).toHaveTextContent(`${title}: Its steps are not done yet`),
    );
    expect(
      screen.getByRole("button", { name: `Mark done: ${title}` }),
    ).toBeVisible();
    expect(screen.queryByRole("button", { name: "Undo" })).toBeNull();
  });

  it("answers an option once, and the refetched decision drops its pair", async () => {
    let answered = false;
    const decision = decisionRecord();
    setup(
      () =>
        answered
          ? decisionRecord({
              options: decision.options.map((o) => ({ ...o, actions: [] })),
            })
          : decision,
      {
        onWrite: () => {
          answered = true;
        },
      },
    );
    const yes = screen.getByRole("button", { name: "Yes: Cedar shakes" });
    fireEvent.click(yes);
    fireEvent.click(yes);
    await waitFor(() => expect(toast()).toHaveTextContent("Cedar shakes: yes"));
    await waitFor(() =>
      expect(
        screen.queryByRole("button", { name: "Yes: Cedar shakes" }),
      ).toBeNull(),
    );
    expect(sent).toEqual([`PATCH /api/v1/home/items/${IDS.optionC}`]);
  });

  it("sends one write per record at a time, whichever control starts it, and shows it busy on that option alone", async () => {
    let release: () => void = () => {};
    const hold = new Promise<void>((done) => (release = done));
    const decision = decisionRecord();
    setup(
      () =>
        decisionRecord({
          options: decision.options.map((o) =>
            o.id === IDS.optionB ? { ...o, actions: answers(o.id) } : o,
          ),
        }),
      { hold },
    );
    const yesC = screen.getByRole("button", { name: "Yes: Cedar shakes" });
    const yesB = screen.getByRole("button", {
      name: "Yes: Standing-seam metal",
    });
    fireEvent.click(yesC);
    await waitFor(() => expect(yesC).toHaveAttribute("aria-busy", "true"));
    const noC = screen.getByRole("button", { name: "No: Cedar shakes" });
    fireEvent.click(noC);
    expect(noC).not.toHaveAttribute("aria-busy");
    expect(yesB).not.toHaveAttribute("aria-busy");
    // The spinner covers the hidden label, so no button changes width.
    expect(within(yesC).getByText("Yes")).toHaveClass("invisible");
    expect(yesC.querySelector("svg")).toHaveClass("absolute");
    expect(within(yesB).getByText("Yes")).not.toHaveClass("invisible");
    // Another option is another record: its write is sent at once.
    fireEvent.click(yesB);
    await waitFor(() => expect(yesB).toHaveAttribute("aria-busy", "true"));
    await act(async () => release());
    // Both writes are released at once, and the toast is the last one's, with its Undo.
    await waitFor(() =>
      expect(toast()).toHaveTextContent("Standing-seam metal: yes"),
    );
    await waitFor(() => expect(yesC).not.toHaveAttribute("aria-busy"));
    expect(toast()).toHaveTextContent("Standing-seam metal: yes");
    expect(screen.getByRole("button", { name: "Undo" })).toBeVisible();
    expect(sent).toEqual([
      `PATCH /api/v1/home/items/${IDS.optionC}`,
      `PATCH /api/v1/home/items/${IDS.optionB}`,
    ]);
  });

  it("reopens a done task by its toggle, and Undo marks it done again", async () => {
    const bodies: unknown[] = [];
    let done = true;
    setup(() => taskAs(done));
    server.use(
      http.patch("/api/v1/home/items/:id", async ({ request }) => {
        bodies.push(await request.json());
        done = false;
        return saved();
      }),
      http.post(UNDO, () => {
        done = true;
        return HttpResponse.json({ undone: true });
      }),
    );
    const title = taskRecord().title;
    fireEvent.click(screen.getByRole("button", { name: `Reopen: ${title}` }));
    await waitFor(() =>
      expect(toast()).toHaveTextContent(`${title}: reopened`),
    );
    expect(
      await screen.findByRole("button", { name: `Mark done: ${title}` }),
    ).toBeVisible();
    await act(async () => {
      fireEvent.keyDown(window, { key: "z", ctrlKey: true });
    });
    await waitFor(() => expect(toast()).toHaveTextContent(`${title}: undone`));
    expect(bodies).toMatchObject([
      { changes: { status: "open" }, expect: { status: "done" } },
    ]);
    expect(
      await screen.findByRole("button", { name: `Reopen: ${title}` }),
    ).toBeVisible();
  });

  it("fades the circle while its write is sent, at the same size", async () => {
    let release: () => void = () => {};
    const hold = new Promise<void>((done) => (release = done));
    setup(() => taskAs(false), { hold });
    const title = taskRecord().title;
    const circle = screen.getByRole("button", { name: `Mark done: ${title}` });
    const mark = circle.firstElementChild;
    expect(mark).not.toHaveClass("opacity-50");
    fireEvent.click(circle);
    expect(circle).toHaveClass("cursor-progress", "size-7");
    expect(mark).toHaveClass("opacity-50", "size-6");
    await act(async () => release());
    await waitFor(() => expect(toast()).toHaveTextContent(`${title}: done`));
    expect(mark).not.toHaveClass("opacity-50");
  });

  it("writes the status the circle's toggle sends, expecting the one it says", async () => {
    const bodies: unknown[] = [];
    setup(() =>
      taskRecord({
        toggle: {
          key: "done",
          label: "Mark done",
          defaults: { status: "done" },
          expect_status: "on_hold",
        },
      }),
    );
    // After setup's handlers, so it answers the write first.
    server.use(
      http.patch("/api/v1/home/items/:id", async ({ request }) => {
        bodies.push(await request.json());
        return saved();
      }),
    );
    fireEvent.click(
      screen.getByRole("button", { name: `Mark done: ${taskRecord().title}` }),
    );
    await waitFor(() => expect(bodies).toHaveLength(1));
    expect(bodies[0]).toMatchObject({
      changes: { status: "done" },
      expect: { status: "on_hold" },
    });
  });

  it("holds a decision's pick for that decision only", async () => {
    const { swap } = setup(() => decisionRecord());
    fireEvent.click(screen.getByRole("radio", { name: "Standing-seam metal" }));
    expect(screen.getByRole("button", { name: "Choose" })).toBeEnabled();
    swap(decisionRecord({ id: IDS.kitchen, title: "Which range hood?" }));
    await screen.findByRole("heading", { level: 2, name: "Which range hood?" });
    expect(
      screen.getByRole("radio", { name: "Standing-seam metal" }),
    ).not.toBeChecked();
    expect(screen.getByRole("button", { name: "Choose" })).toBeDisabled();
  });

  it("answers Yes in place, and focus moves from the gone pair to the title", async () => {
    const proposed = taskRecord({
      actions: answers(IDS.task),
    });
    let answered = false;
    setup(
      () =>
        answered
          ? {
              ...proposed,
              actions: [],
              status: { text: "Ready", tone: "primary" },
            }
          : proposed,
      {
        onWrite: () => {
          answered = true;
        },
      },
    );
    const yes = screen.getByRole("button", { name: "Yes" });
    yes.focus();
    fireEvent.click(yes);
    await waitFor(() =>
      expect(toast()).toHaveTextContent(`${proposed.title}: yes`),
    );
    await waitFor(() =>
      expect(screen.queryByRole("button", { name: "Yes" })).toBeNull(),
    );
    expect(
      screen.getByRole("heading", { level: 2, name: proposed.title }),
    ).toHaveFocus();
  });

  it("opens LinksForm on the record read's blockers and places", async () => {
    setup(() => taskRecord());
    const dialog = await openAction("Comes after and places");
    expect(
      await within(dialog).findByRole("button", {
        name: "Remove Pick the shingle color",
      }),
    ).toBeVisible();
    expect(within(dialog).getByText("Attic")).toBeVisible();
  });

  it("offers the record read's blocker choices in LinksForm", async () => {
    setup(() => taskRecord());
    const dialog = await openAction("Comes after and places");
    const select = await within(dialog).findByRole("combobox", {
      name: "Add a blocker",
    });
    expect(
      within(select)
        .getAllByRole("option")
        .map((o) => o.textContent),
    ).toEqual([
      "Choose an item",
      "Order the shingles",
      "Patch the attic ceiling",
    ]);
  });

  it("chases in one press, with every value the action sends", async () => {
    const bodies: unknown[] = [];
    setup(() => taskRecord());
    server.use(
      http.patch("/api/v1/home/items/:id", async ({ request }) => {
        bodies.push(await request.json());
        return saved();
      }),
    );
    fireEvent.click(screen.getByRole("button", { name: "Chased today" }));
    await waitFor(() =>
      expect(toast()).toHaveTextContent(`${taskRecord().title}: chased`),
    );
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(bodies).toEqual([
      {
        changes: { asked_on: "2026-12-17", expect_by: null },
        why: "Chased today",
      },
    ]);
  });

  it("a field just set stays in the details, and one cleared stays above them", async () => {
    let values: Partial<ItemValues> = {};
    const { refetch } = setup(() => taskRecord({}, values));
    const labels = () =>
      [...document.querySelectorAll("aside dt")].map((dt) => dt.textContent);
    expect(labels()).toContain("Expected");
    expect(labels()).not.toContain("Target");
    fireEvent.click(screen.getByRole("button", { name: "Show details" }));
    const before = labels();
    expect(before.indexOf("Target")).toBeGreaterThan(before.indexOf("Changed"));

    values = { target: "2027-01-05", expect_by: null };
    await refetch();
    const target = screen.getByText("Target").nextElementSibling;
    await waitFor(() => expect(target).toHaveTextContent("Jan 5"));
    expect(labels()).toEqual(before);
  });

  it("shows an item's notes in their place, empty or not, and none of a person's or firm's", async () => {
    const { swap } = setup(() => taskRecord({}, { notes: null }));
    const notes = screen.getByRole("textbox", {
      name: `Change Notes: ${taskRecord().title}`,
    });
    expect(notes).toHaveValue("");
    expect(
      screen
        .getByRole("button", { name: "Show details" })
        .compareDocumentPosition(notes) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    swap(partyRecord());
    await screen.findByRole("heading", { level: 2, name: "Summit Roofing" });
    expect(screen.queryByRole("textbox", { name: /Notes/ })).toBeNull();
    expect(screen.queryByRole("button", { name: "Show details" })).toBeNull();
  });

  it("keeps Choose off until an option is picked, then opens ChooseForm with it", async () => {
    setup(() => decisionRecord());
    const choose = screen.getByRole("button", { name: "Choose" });
    expect(choose).toBeDisabled();
    fireEvent.click(screen.getByRole("radio", { name: "Standing-seam metal" }));
    expect(choose).toBeEnabled();
    fireEvent.click(choose);
    const dialog = await screen.findByRole("dialog", { name: "Choose" });
    expect(dialog).toHaveTextContent("Standing-seam metal");
  });

  it("adds a task and a decision at the foot of a project's steps", async () => {
    const add = projectRecord().lists[0].adds[0];
    setup(() => projectRecord());
    const steps = screen.getByRole("heading", { name: "Steps" })
      .parentElement as HTMLElement;
    expect(
      within(steps)
        .getAllByRole("textbox")
        .map((el) => el.getAttribute("aria-label")),
    ).toEqual(["Add task", "Add decision"]);
    expect(screen.queryByRole("button", { name: /^Add / })).toBeNull();
    const field = within(steps).getByRole("textbox", { name: "Add task" });
    fireEvent.change(field, { target: { value: "Seal the vents" } });
    fireEvent.keyDown(field, { key: "Enter" });
    await waitFor(() => expect(sent).toEqual(["POST /api/v1/home/items"]));
    expect(add.defaults).toEqual({ parent_id: IDS.project });
  });

  it("adds an option to an open decision, the first one too", () => {
    setup(() => decisionRecord({ options: [], pick: null }));
    const options = screen.getByRole("heading", { name: "Options" })
      .parentElement as HTMLElement;
    expect(
      within(options).getByRole("textbox", { name: "Add option" }),
    ).toBeVisible();
  });

  it("adds a place inside a place with none", () => {
    const [inside] = placeRecord().lists;
    setup(() => placeRecord({ lists: [{ ...inside, entries: [] }] }));
    const list = screen.getByRole("heading", { name: "Inside it" })
      .parentElement as HTMLElement;
    expect(
      within(list).getByRole("textbox", { name: "Add place" }),
    ).toBeVisible();
  });

  it("a party's work ends with one quiet Add, which asks for the project", async () => {
    setup(() => partyRecord());
    const name = "Add task for Summit Roofing";
    const add = screen.getByRole("button", { name });
    expect(add.closest("section")).not.toContainElement(
      screen.queryByRole("heading", { name: "Kitchen" }),
    );
    expect(add.closest("li")).toBeVisible();
    fireEvent.click(add);
    const dialog = await screen.findByRole("dialog", { name });
    expect(
      within(dialog).getByRole("combobox", { name: "Project" }),
    ).toBeVisible();
  });

  it("a project's steps end with a line for each Add", () => {
    setup(() => projectRecord());
    const line = (name: string) =>
      screen.getByRole("textbox", { name }).closest("li");
    expect(line("Add task")?.nextElementSibling).toBe(line("Add decision"));
  });

  it("edits a party's fields where they are read, and opens no form", () => {
    setup(() => partyRecord());
    expect(
      screen.getByRole("textbox", { name: "Rename: Summit Roofing" }),
    ).toBeVisible();
    expect(
      screen.getByRole("textbox", {
        name: "Change Other names: Summit Roofing",
      }),
    ).toHaveValue("Summit Roofing and Gutters");
    expect(
      screen.getByRole("button", { name: "Change Kind: Summit Roofing" }),
    ).toBeVisible();
    expect(screen.queryByRole("button", { name: "Change" })).toBeNull();
  });
});
