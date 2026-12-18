import { HttpResponse, http } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type {
  AddBlockerRequest,
  CreateItemRequest,
  SetDateRequest,
  UpdateItemRequest,
} from "@/api/generated/model";
import { UndoToastProvider } from "@/components/UndoToast";

import { useIdentityStore } from "@/lib/identity";
import {
  homeDown,
  IDS,
  makeCostLine,
  makeEntry,
  makeHome,
  makeItem,
  makeProjectPage,
  makeRoofCosts,
  makeRow,
  refusal,
  serveHome,
} from "@/test/home-fixtures";
import { ALICE_ID } from "@/test/persons";
import { server } from "@/test/server";
import {
  renderRoute,
  screen,
  userEvent,
  waitFor,
  within,
} from "@/test/test-utils";
import { ProjectPage } from "./ProjectPage";

function renderProject(hash = "") {
  return renderRoute(
    <UndoToastProvider>
      <ProjectPage />
    </UndoToastProvider>,
    {
      path: "/home/projects/:id",
      url: `/home/projects/${IDS.shed}${hash}`,
    },
  );
}

/** Opens Pour the pad's row in place, for its facts and row actions. */
async function openPad(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole("button", { name: "Pour the pad" }));
}

describe("ProjectPage", () => {
  beforeEach(() => {
    useIdentityStore.setState({ currentPersonId: ALICE_ID });
  });

  it("leads with the project's line, then Next and Waiting, with what is settled folded", async () => {
    serveHome({
      projectPage: makeProjectPage({
        waiting: [
          makeRow({
            id: IDS.quote,
            title: "Fence quote",
            meta: "",
            waits: "Waits on: Oak Fence Co, asked Nov 2",
            can_mark_done: false,
          }),
        ],
      }),
      history: [makeEntry({ headline: "Added", why: "Started the shed" })],
    });
    const user = userEvent.setup();
    const { container } = renderProject();

    expect(
      await screen.findByText("Not started · Not known: 1 task has no date"),
    ).toBeInTheDocument();
    expect(screen.getByText("1 of 3 tasks done")).toBeInTheDocument();
    expect(screen.getByText("Owner Alice · Target Mar 1")).toBeInTheDocument();
    const next = screen.getByRole("region", { name: "Next" });
    expect(next).toHaveTextContent("Due Dec 20");
    expect(
      within(next).getByRole("link", { name: "After: Shed roof" }),
    ).toHaveAttribute("href", `/home/decisions/${IDS.roof}`);
    expect(
      within(next).getByRole("link", { name: "Shed roof" }),
    ).toHaveAttribute("href", `/home/decisions/${IDS.roof}`);
    expect(screen.getByRole("region", { name: "Waiting" })).toHaveTextContent(
      "Waits on: Oak Fence Co, asked Nov 2",
    );
    const settled = screen.getByRole("region", { name: "Done" });
    expect(settled).not.toHaveTextContent("Clear the site");
    await user.click(within(settled).getByRole("button", { name: "Show 1" }));
    expect(settled).toHaveTextContent("Clear the site");
    // A row keeps Done and its title; its edits wait behind the title.
    expect(
      screen.queryByRole("button", { name: "Dates: Pour the pad" }),
    ).toBeNull();

    const history = screen.getByRole("region", { name: "History" });
    expect(history).not.toHaveTextContent("Started the shed");
    await user.click(
      within(history).getByRole("button", { name: "What changed, and why" }),
    );
    await waitFor(() => expect(history).toHaveTextContent("Started the shed"));
    // A project with no cost lines has no Costs card.
    expect(screen.queryByRole("region", { name: "Costs" })).toBeNull();
    expect(container.textContent).not.toMatch(/\bW-\d+/);
  });

  it("opens a task in place to its facts with sources, its actions, and its history", async () => {
    let reads = 0;
    serveHome();
    server.use(
      http.get("/api/v1/home/records/:id/history", () => {
        reads += 1;
        return HttpResponse.json({
          entries: [
            makeEntry({
              headline: "Dropped",
              details: ["Target removed"],
              by: "Alice's agent · from an email",
              state: "Undone",
            }),
          ],
          agents_note: "Agent changes came through “writer”.",
        });
      }),
    );
    const user = userEvent.setup();
    renderProject();

    await openPad(user);
    const pad = screen.getByRole("button", { name: "Pour the pad" });
    expect(pad).toHaveAttribute("aria-expanded", "true");
    const row = pad.closest("li") as HTMLElement;
    expect(within(row).getByText("Where")).toBeInTheDocument();
    expect(within(row).getByText("Back yard")).toBeInTheDocument();
    expect(within(row).getByText("Dec 20 (the plan)")).toBeInTheDocument();
    // Its line says what it comes after, once.
    expect(within(row).getAllByText(/Shed roof/)).toHaveLength(1);
    for (const action of ["Change", "Dates", "Blockers and places"]) {
      expect(
        within(row).getByRole("button", { name: `${action}: Pour the pad` }),
      ).toBeInTheDocument();
    }
    // The history loads when it is asked for.
    expect(reads).toBe(0);
    await user.click(within(row).getByRole("button", { name: "History" }));
    await waitFor(() => expect(row).toHaveTextContent("Rain all week"));
    expect(row).toHaveTextContent("Dropped Undone");
    expect(row).toHaveTextContent("Target removed");
    expect(row).toHaveTextContent("Alice's agent · from an email");
    expect(row).toHaveTextContent("Agent changes came through “writer”.");
    await user.click(within(row).getByRole("button", { name: "History" }));
    expect(row).not.toHaveTextContent("Rain all week");
  });

  it("opens a task the read of Home does not have yet, with no actions", async () => {
    const row = makeRow(
      { id: IDS.quote, title: "Fence quote" },
      { facts: [{ label: "Who", value: "Oak Fence Co" }] },
    );
    serveHome({ projectPage: makeProjectPage({ next: [row] }) });
    const user = userEvent.setup();
    renderProject();

    await user.click(
      await screen.findByRole("button", { name: "Fence quote" }),
    );
    expect(screen.getByText("Oak Fence Co")).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Change: Fence quote" }),
    ).toBeNull();
  });

  it("opens a closed task to why it closed, with Change alone", async () => {
    const home = makeHome();
    home.items.push(
      makeItem({
        id: IDS.quote,
        title: "Answer about the visit",
        status: "dropped",
      }),
    );
    serveHome({
      home,
      projectPage: makeProjectPage({
        settled: [
          makeRow(
            {
              id: IDS.quote,
              title: "Answer about the visit",
              status: "dropped",
              meta: "Dropped Dec 9",
              can_mark_done: false,
            },
            { reason: "Alice asked to remove it." },
          ),
        ],
      }),
    });
    const user = userEvent.setup();
    renderProject();

    await user.click(await screen.findByRole("button", { name: "Show 1" }));
    const title = screen.getByRole("button", {
      name: "Answer about the visit",
    });
    const row = title.closest("li") as HTMLElement;
    expect(row.textContent).toBe("Answer about the visitDropped Dec 9");
    await user.click(title);
    expect(row).toHaveTextContent("Alice asked to remove it.");
    expect(
      within(row)
        .getAllByRole("button")
        .map((b) => b.getAttribute("aria-label") ?? b.textContent),
    ).toEqual([
      "Answer about the visit",
      "Change: Answer about the visit",
      "History",
    ]);
  });

  it("opens at the linked task's row and highlights it", async () => {
    const scroll = vi.spyOn(Element.prototype, "scrollIntoView");
    serveHome();
    renderProject(`#item-${IDS.pad}`);

    const next = await screen.findByRole("region", { name: "Next" });
    const pad = within(next)
      .getByRole("button", { name: "Pour the pad" })
      .closest("li") as HTMLElement;
    await waitFor(() => expect(scroll.mock.contexts).toContain(pad));
    expect(pad).toHaveClass("border-l-primary");
    expect(
      within(pad).getByRole("button", { name: "Pour the pad" }),
    ).toHaveAttribute("aria-expanded", "true");
    scroll.mockRestore();
  });

  it.each([
    ["past the first five in Next", "Next", "Show 1 more"],
    ["in the folded Done group", "Done", "Show 1"],
  ])(
    "unfolds, scrolls to, and highlights a linked row %s",
    async (_, section, fold) => {
      const scroll = vi.spyOn(Element.prototype, "scrollIntoView");
      const chores = Array.from({ length: 5 }, (_, i) =>
        makeRow({
          id: `40000000-0000-0000-0000-00000000000${i}`,
          title: `Chore ${i}`,
        }),
      );
      const target = makeRow({ id: IDS.fence, title: "Paint the fence" });
      serveHome({
        projectPage: makeProjectPage(
          section === "Next"
            ? { next: [...chores, target] }
            : {
                settled: [
                  { ...target, line: { ...target.line, status: "done" } },
                ],
              },
        ),
      });
      renderProject(`#item-${IDS.fence}`);

      const region = await screen.findByRole("region", { name: section });
      const row = (
        await within(region).findByRole("button", { name: "Paint the fence" })
      ).closest("li") as HTMLElement;
      await waitFor(() => expect(scroll.mock.contexts).toContain(row));
      expect(row).toHaveClass("border-l-primary");
      expect(
        within(region).queryByRole("button", { name: fold }),
      ).not.toBeInTheDocument();
      scroll.mockRestore();
    },
  );

  it("says yes or no to a proposal in one tap, with an Undo", async () => {
    const sent: UpdateItemRequest[] = [];
    serveHome({
      projectPage: makeProjectPage({
        next: [
          makeRow({
            id: IDS.quote,
            title: "Stain the shed",
            status: "proposed",
            meta: "Say yes or no",
            badge: "Proposed",
            can_mark_done: false,
            can_answer: true,
          }),
        ],
      }),
    });
    server.use(
      http.patch("/api/v1/home/items/:id", async ({ request }) => {
        sent.push((await request.json()) as UpdateItemRequest);
        return HttpResponse.json(IDS.quote);
      }),
    );
    const user = userEvent.setup();
    renderProject();

    await user.click(
      await screen.findByRole("button", { name: "Yes: Stain the shed" }),
    );
    const notice = await screen.findByRole("status");
    await waitFor(() =>
      expect(notice).toHaveTextContent("Said yes to Stain the shed."),
    );
    await user.click(screen.getByRole("button", { name: "Undo" }));
    await waitFor(() =>
      expect(notice).toHaveTextContent(
        "Stain the shed waits for an answer again.",
      ),
    );
    expect(sent).toEqual([
      {
        changes: { status: "open" },
        expect: { status: "proposed" },
        why: "Said yes on the Home page",
      },
      {
        changes: { status: "proposed" },
        expect: { status: "open" },
        why: "Undid an answer on the Home page",
      },
    ]);
  });
  it("will not save a date move without a why", async () => {
    let sent: SetDateRequest | undefined;
    serveHome();
    server.use(
      http.put("/api/v1/home/items/:id/dates/:kind", async ({ request }) => {
        sent = (await request.json()) as SetDateRequest;
        return HttpResponse.json({});
      }),
    );
    const user = userEvent.setup();
    renderProject();

    await openPad(user);
    await user.click(
      screen.getByRole("button", { name: "Dates: Pour the pad" }),
    );
    const dialog = screen.getByRole("dialog");
    const date = within(dialog).getByLabelText("Date");
    await user.clear(date);
    await user.type(date, "2027-01-05");
    await user.clear(within(dialog).getByLabelText(/^Source/));
    await user.type(within(dialog).getByLabelText(/^Source/), "a call");
    const save = within(dialog).getByRole("button", { name: "Save the date" });
    expect(save).toBeDisabled();
    expect(within(dialog).getByLabelText(/^Why \(needed\)/)).toBeRequired();

    await user.type(
      within(dialog).getByLabelText(/^Why/),
      "The concrete is late",
    );
    expect(save).toBeEnabled();
    await user.click(save);
    await waitFor(() =>
      expect(sent).toEqual({
        value: "2027-01-05",
        source: "a call",
        why: "The concrete is late",
      }),
    );
  });

  it("asks a why when the item form moves a date, and sends the value read", async () => {
    let sent: UpdateItemRequest | undefined;
    serveHome();
    server.use(
      http.patch("/api/v1/home/items/:id", async ({ request }) => {
        sent = (await request.json()) as UpdateItemRequest;
        return HttpResponse.json(IDS.pad);
      }),
    );
    const user = userEvent.setup();
    renderProject();

    await openPad(user);
    await user.click(
      screen.getByRole("button", { name: "Change: Pour the pad" }),
    );
    const dialog = screen.getByRole("dialog");
    await user.click(
      within(dialog).getByRole("button", { name: "More fields" }),
    );
    await user.type(within(dialog).getByLabelText("Target"), "2027-02-01");
    const save = within(dialog).getByRole("button", { name: "Save changes" });
    expect(save).toBeDisabled();
    await user.type(
      within(dialog).getByLabelText(/^Why/),
      "Waiting on the slab",
    );
    await user.click(save);
    await waitFor(() =>
      expect(sent).toEqual({
        changes: { target: "2027-02-01" },
        expect: { target: null },
        why: "Waiting on the slab",
      }),
    );
  });

  it("shows a refusal's reason in plain words, and a loop without refs", async () => {
    serveHome();
    let calls = 0;
    server.use(
      http.patch("/api/v1/home/items/:id", () => {
        calls += 1;
        return calls === 1
          ? refusal(
              "VALIDATION_ERROR",
              "A firm due names who set it and what a miss costs",
            )
          : refusal("LOOP", "That would make a loop: W-1 -> W-3");
      }),
    );
    const user = userEvent.setup();
    renderProject();

    await openPad(user);
    await user.click(
      screen.getByRole("button", { name: "Change: Pour the pad" }),
    );
    const dialog = screen.getByRole("dialog");
    await user.click(
      within(dialog).getByRole("button", { name: "More fields" }),
    );
    await user.type(within(dialog).getByLabelText("Lead time (days)"), "3");
    await user.click(
      within(dialog).getByRole("button", { name: "Save changes" }),
    );
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "A firm due names who set it and what a miss costs",
    );

    await user.click(
      within(dialog).getByRole("button", { name: "Save changes" }),
    );
    await waitFor(() =>
      expect(within(dialog).getByRole("alert")).toHaveTextContent(
        "That would make a loop",
      ),
    );
    expect(within(dialog).getByRole("alert").textContent).not.toMatch(/W-\d/);
  });

  it("asks the blocker's why before its Add, and sends it", async () => {
    let sent: AddBlockerRequest | undefined;
    serveHome();
    server.use(
      http.post("/api/v1/home/items/:id/blockers", async ({ request }) => {
        sent = (await request.json()) as AddBlockerRequest;
        return HttpResponse.json("link-id", { status: 201 });
      }),
    );
    const user = userEvent.setup();
    renderProject();

    await openPad(user);
    await user.click(
      screen.getByRole("button", { name: "Blockers and places: Pour the pad" }),
    );
    const dialog = screen.getByRole("dialog");
    const why = within(dialog).getByLabelText(/^Why/);
    const blocker = within(dialog).getByLabelText("Add a blocker");
    expect(
      why.compareDocumentPosition(blocker) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();

    await user.type(why, "Shingles come first");
    await user.selectOptions(blocker, "Order shingles");
    await user.click(within(dialog).getAllByRole("button", { name: "Add" })[0]);
    await waitFor(() =>
      expect(sent).toEqual({
        blocker_id: IDS.shingles,
        why: "Shingles come first",
      }),
    );
  });

  it("marks an open task done in one tap, with an Undo", async () => {
    let sent: UpdateItemRequest | undefined;
    serveHome();
    server.use(
      http.patch("/api/v1/home/items/:id", async ({ request }) => {
        sent = (await request.json()) as UpdateItemRequest;
        return HttpResponse.json(IDS.pad);
      }),
    );
    const user = userEvent.setup();
    renderProject();

    await user.click(
      await screen.findByRole("button", { name: "Done: Pour the pad" }),
    );
    await waitFor(() =>
      expect(sent).toEqual({
        changes: { status: "done" },
        expect: { status: "open" },
        why: "Marked done on the Home page",
      }),
    );
    const notice = await screen.findByRole("status");
    await waitFor(() =>
      expect(notice).toHaveTextContent("Marked done: Pour the pad."),
    );
    // The page's lines say which offer it: not the decision.
    expect(screen.getAllByRole("button", { name: /^Done: / })).toHaveLength(1);
  });

  it("keeps the rarer fields behind More fields until one holds a value", async () => {
    serveHome();
    const user = userEvent.setup();
    renderProject();

    await user.click(await screen.findByRole("button", { name: "Add a task" }));
    let dialog = screen.getByRole("dialog");
    const more = within(dialog).getByRole("button", { name: "More fields" });
    expect(more).toHaveAttribute("aria-expanded", "false");
    expect(within(dialog).queryByLabelText("Target")).toBeNull();
    expect(within(dialog).getByLabelText("Doer")).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Cancel" }));

    await user.click(
      screen.getByRole("button", { name: "More for Build the shed" }),
    );
    await user.click(
      screen.getByRole("button", { name: "Change the project" }),
    );
    dialog = screen.getByRole("dialog");
    expect(
      within(dialog).getByRole("button", { name: "More fields" }),
    ).toHaveAttribute("aria-expanded", "true");
    expect(within(dialog).getByLabelText("Target")).toHaveValue("2027-03-01");
  });

  it("adds a task under the project", async () => {
    let created: CreateItemRequest | undefined;
    serveHome();
    server.use(
      http.post("/api/v1/home/items", async ({ request }) => {
        created = (await request.json()) as CreateItemRequest;
        return HttpResponse.json("new-id", { status: 201 });
      }),
    );
    const user = userEvent.setup();
    renderProject();

    await user.click(await screen.findByRole("button", { name: "Add a task" }));
    const dialog = screen.getByRole("dialog");
    await user.type(within(dialog).getByLabelText("Title"), "Frame the walls");
    await user.selectOptions(
      within(dialog).getByLabelText("Doer"),
      "Oak Fence Co",
    );
    await user.click(
      within(dialog).getByRole("button", { name: "Add the task" }),
    );
    await waitFor(() =>
      expect(created).toEqual({
        type: "task",
        title: "Frame the walls",
        parent_id: IDS.shed,
        status: "open",
        fields: { doer_party_id: IDS.firm },
        why: "Added a task on the Home page",
      }),
    );
  });

  it("shows its items' cost lines, labeled with the snapshot's date", async () => {
    const roof = makeRoofCosts();
    serveHome({
      costs: {
        ...roof,
        groups: [
          {
            item_id: IDS.pad,
            title: "Pour the pad",
            status: "open",
            dropped: false,
            lines: [
              makeCostLine({
                line_key: "L4",
                label: "Concrete",
                low: "600.00",
                high: "800.00",
                committed: "700.00",
                forecast: "700.00",
              }),
            ],
            low: "600.00",
            high: "800.00",
            committed: "700.00",
            forecast: "700.00",
          },
          ...roof.groups,
        ],
        low: "2850.00",
        high: "3950.00",
        committed: "880.00",
        forecast: "2400.00",
      },
    });
    renderProject();

    const costs = await screen.findByRole("region", { name: "Costs" });
    expect(costs).toHaveTextContent("From the plan model, as of Dec 1, 2026");
    const pad = within(costs).getByRole("table", {
      name: "Cost lines for Pour the pad",
    });
    expect(
      within(pad).getByRole("row", { name: /Concrete/ }),
    ).toHaveTextContent("$600.00$800.00$700.00$700.00");
    expect(
      within(costs).getByRole("table", { name: "Cost lines for Shingle roof" }),
    ).toHaveTextContent("Dropped");
    // No total: a decision's options are alternatives, so a sum across them misleads.
    expect(
      within(costs).queryByRole("table", { name: "Total" }),
    ).not.toBeInTheDocument();
  });

  it("says so when no project has the id", async () => {
    serveHome();
    renderRoute(
      <UndoToastProvider>
        <ProjectPage />
      </UndoToastProvider>,
      {
        path: "/home/projects/:id",
        url: "/home/projects/missing",
      },
    );
    expect(
      await screen.findByRole("heading", { name: "No such project" }),
    ).toBeInTheDocument();
  });

  it("shows the load error, then the project after Try Again", async () => {
    serveHome();
    server.use(homeDown());
    renderProject();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "An unexpected error occurred",
    );
    serveHome();
    await userEvent
      .setup()
      .click(screen.getByRole("button", { name: "Try Again" }));
    expect(
      await screen.findByRole("heading", { level: 1, name: "Build the shed" }),
    ).toBeInTheDocument();
  });
});
