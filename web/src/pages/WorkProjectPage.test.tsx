import { HttpResponse, http } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type {
  AddLinkRequest,
  CreateItemRequest,
  SetDateRequest,
  UpdateItemRequest,
} from "@/api/generated/model";
import { useIdentityStore } from "@/lib/identity";
import { ALICE_ID } from "@/test/persons";
import { server } from "@/test/server";
import {
  renderRoute,
  screen,
  userEvent,
  waitFor,
  within,
} from "@/test/test-utils";
import {
  IDS,
  makeChange,
  makeCostLine,
  makeRoofCosts,
  refusal,
  serveWork,
  trackerDown,
} from "@/test/work-fixtures";
import { WorkProjectPage } from "./WorkProjectPage";

function renderProject(hash = "") {
  return renderRoute(<WorkProjectPage />, {
    path: "/work/projects/:id",
    url: `/work/projects/${IDS.shed}${hash}`,
  });
}

describe("WorkProjectPage", () => {
  beforeEach(() => {
    useIdentityStore.setState({ currentPersonId: ALICE_ID });
  });

  it("lists its items with state, blockers, places, and dates with their sources", async () => {
    serveWork({
      history: [
        makeChange({
          record_id: IDS.shed,
          field: "ref",
          old_value: null,
          new_value: "W-7",
          why: "Started the shed",
        }),
        makeChange({
          record_id: IDS.shed,
          field: "title",
          old_value: null,
          new_value: "Build the shed",
          why: "Started the shed",
        }),
      ],
    });
    const { container } = renderProject();

    const items = await screen.findByRole("region", { name: "Items" });
    const pad = within(items)
      .getByText("Pour the pad")
      .closest("li") as HTMLElement;
    expect(pad).toHaveTextContent("Ready");
    expect(pad).toHaveTextContent("Blocked by Shed roof");
    expect(pad).toHaveTextContent("At Back yard");
    expect(pad).toHaveTextContent("Finish Dec 20 (the plan)");
    expect(
      within(items).getByRole("link", { name: "Shed roof" }),
    ).toHaveAttribute("href", `/work/decisions/${IDS.roof}`);

    const history = screen.getByRole("region", { name: "History" });
    await waitFor(() =>
      expect(history).toHaveTextContent("Title: Build the shed"),
    );
    expect(container.textContent).not.toMatch(/\bW-\d+/);
  });

  it("shows the project's health as a pill beside its state", async () => {
    serveWork();
    renderProject();

    const health = await screen.findByText("On track");
    expect(health).toHaveClass("bg-primary-muted");
    expect(health.querySelector("svg")).not.toBeNull();
  });

  it("opens at the linked task's row and highlights it", async () => {
    const scroll = vi.spyOn(Element.prototype, "scrollIntoView");
    serveWork();
    renderProject(`#item-${IDS.pad}`);

    const items = await screen.findByRole("region", { name: "Items" });
    const pad = within(items)
      .getByText("Pour the pad")
      .closest("li") as HTMLElement;
    await waitFor(() => expect(scroll.mock.contexts).toContain(pad));
    expect(pad).toHaveClass("bg-primary-muted");
    scroll.mockRestore();
  });

  it("will not save a date move without a why", async () => {
    let sent: SetDateRequest | undefined;
    serveWork();
    server.use(
      http.put("/api/v1/work/items/:id/dates/:kind", async ({ request }) => {
        sent = (await request.json()) as SetDateRequest;
        return HttpResponse.json({});
      }),
    );
    const user = userEvent.setup();
    renderProject();

    await user.click(
      await screen.findByRole("button", { name: "Dates: Pour the pad" }),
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
    serveWork();
    server.use(
      http.patch("/api/v1/work/items/:id", async ({ request }) => {
        sent = (await request.json()) as UpdateItemRequest;
        return HttpResponse.json(IDS.pad);
      }),
    );
    const user = userEvent.setup();
    renderProject();

    await user.click(
      await screen.findByRole("button", { name: "Change: Pour the pad" }),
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
    serveWork();
    let calls = 0;
    server.use(
      http.patch("/api/v1/work/items/:id", () => {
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

    await user.click(
      await screen.findByRole("button", { name: "Change: Pour the pad" }),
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
    let sent: AddLinkRequest | undefined;
    serveWork();
    server.use(
      http.post("/api/v1/work/items/:id/links", async ({ request }) => {
        sent = (await request.json()) as AddLinkRequest;
        return HttpResponse.json("link-id", { status: 201 });
      }),
    );
    const user = userEvent.setup();
    renderProject();

    await user.click(
      await screen.findByRole("button", {
        name: "Links: Pour the pad",
      }),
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

  it("marks an open task done in one tap", async () => {
    let sent: UpdateItemRequest | undefined;
    serveWork();
    server.use(
      http.patch("/api/v1/work/items/:id", async ({ request }) => {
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
        why: "Marked done on the Work page",
      }),
    );
    // Only open tasks offer it: not the project, a decision, or an option.
    expect(screen.getAllByRole("button", { name: /^Done: / })).toHaveLength(3);
  });

  it("keeps the rarer fields behind More fields until one holds a value", async () => {
    serveWork();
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
    serveWork();
    server.use(
      http.post("/api/v1/work/items", async ({ request }) => {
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
        why: "Added a task on the Work page",
      }),
    );
  });

  it("shows its items' cost lines, labeled with the snapshot's date", async () => {
    const roof = makeRoofCosts();
    serveWork({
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
    serveWork();
    renderRoute(<WorkProjectPage />, {
      path: "/work/projects/:id",
      url: "/work/projects/missing",
    });
    expect(
      await screen.findByRole("heading", { name: "No such project" }),
    ).toBeInTheDocument();
  });

  it("shows the load error, then the project after Try Again", async () => {
    serveWork();
    server.use(trackerDown());
    renderProject();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "An unexpected error occurred",
    );
    serveWork();
    await userEvent
      .setup()
      .click(screen.getByRole("button", { name: "Try Again" }));
    expect(
      await screen.findByRole("heading", { level: 1, name: "Build the shed" }),
    ).toBeInTheDocument();
  });
});
