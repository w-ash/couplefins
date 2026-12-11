import { HttpResponse, http } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import type {
  CaptureOut,
  CreatePriorityListRequest,
  DismissCaptureRequest,
  FileCaptureRequest,
} from "@/api/generated/model";
import { useIdentityStore } from "@/lib/identity";
import { ALICE_ID } from "@/test/persons";
import { server } from "@/test/server";
import {
  renderWithProviders,
  screen,
  userEvent,
  waitFor,
  within,
} from "@/test/test-utils";
import {
  IDS,
  makeFirstView,
  makeItem,
  makeTracker,
  serveWork,
} from "@/test/work-fixtures";
import { WorkPage } from "./WorkPage";

const CAPTURE: CaptureOut = {
  id: "70000000-0000-0000-0000-000000000001",
  text: "Call the roofer about gutters",
  captured_at: "2026-12-09T15:00:00Z",
};

function region(name: string): HTMLElement {
  return screen.getByRole("region", { name });
}

describe("WorkPage", () => {
  beforeEach(() => {
    useIdentityStore.setState({ currentPersonId: ALICE_ID });
  });

  it("shows the first view: priorities and the four sections", async () => {
    serveWork();
    renderWithProviders(<WorkPage />);

    expect(await screen.findByText("Get the shed going")).toBeInTheDocument();
    for (const name of [
      "Priorities",
      "Decisions due",
      "Yours to do",
      "Waiting on someone",
      "Firm dues",
    ]) {
      expect(region(name)).toBeInTheDocument();
    }
    expect(region("Decisions due")).toHaveTextContent("Shed roof");
    expect(region("Decisions due")).toHaveTextContent("Decide by Dec 15");
    expect(region("Yours to do")).toHaveTextContent("Show 2 more");
    expect(region("Firm dues")).toHaveTextContent("No firm dues.");
    expect(
      within(region("Decisions due")).getByRole("link", { name: "Shed roof" }),
    ).toHaveAttribute("href", `/work/decisions/${IDS.roof}`);
    expect(screen.getByRole("link", { name: "Views" })).toHaveAttribute(
      "href",
      "/work/map",
    );
  });

  it("opens and closes a section's hidden lines in place", async () => {
    serveWork();
    renderWithProviders(<WorkPage />);
    await screen.findByText("Get the shed going");
    const mine = within(region("Yours to do"));

    expect(mine.getAllByRole("listitem")).toHaveLength(5);
    expect(mine.queryByText("Extra job 6")).not.toBeInTheDocument();
    const button = mine.getByRole("button", { name: "Show 2 more" });
    expect(button).toHaveAttribute("aria-expanded", "false");

    await userEvent.click(button);
    expect(mine.getAllByRole("listitem")).toHaveLength(7);
    expect(mine.getByText("Extra job 6")).toBeInTheDocument();
    expect(mine.getByRole("button", { name: "Show fewer" })).toHaveAttribute(
      "aria-expanded",
      "true",
    );

    await userEvent.click(mine.getByRole("button", { name: "Show fewer" }));
    expect(mine.getAllByRole("listitem")).toHaveLength(5);
    expect(
      within(region("Decisions due")).queryByRole("button", { name: /more/ }),
    ).not.toBeInTheDocument();
  });

  it("shows each status's source and date, says a stale one is so, and shows no ref", async () => {
    serveWork();
    const { container } = renderWithProviders(<WorkPage />);

    const waiting = await screen.findByRole("region", {
      name: "Waiting on someone",
    });
    await waitFor(() =>
      expect(waiting).toHaveTextContent("checker · the firm's reply · Dec 3"),
    );
    expect(waiting).toHaveTextContent(
      "May be out of date: waiting longer than expected",
    );
    expect(region("Yours to do")).toHaveTextContent("Alice · email · Dec 3");
    expect(container.textContent).not.toMatch(/\bW-\d+/);
  });

  it("links the held and agent counts to the review page", async () => {
    serveWork();
    renderWithProviders(<WorkPage />);

    const link = await screen.findByRole("link", {
      name: /1 change held for you · 2 agent changes on your items/,
    });
    expect(link).toHaveAttribute("href", "/work/review");
  });

  it("says what to do when there is no priority list", async () => {
    serveWork({
      firstView: makeFirstView({
        steps: [],
        priority_list_writer_id: null,
        priority_list_written_at: null,
        held: 0,
        agent_changes: 0,
      }),
    });
    renderWithProviders(<WorkPage />);

    expect(
      await screen.findByText(
        "No priority list yet. Write one to order this page.",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /held for you/ })).toBeNull();
  });

  it("writes a new priority list, which replaces the shown one", async () => {
    let posted: CreatePriorityListRequest | undefined;
    serveWork();
    server.use(
      http.post("/api/v1/work/priority-lists", async ({ request }) => {
        posted = (await request.json()) as CreatePriorityListRequest;
        serveWork({
          firstView: makeFirstView({
            steps: [{ position: 1, text: "Paint the porch", projects: [] }],
          }),
        });
        return HttpResponse.json({}, { status: 201 });
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(<WorkPage />);

    await user.click(
      await screen.findByRole("button", { name: "Write a new list" }),
    );
    const step = await screen.findByLabelText("Step 1");
    expect(step).toHaveValue("Get the shed going");
    await user.clear(step);
    await user.type(step, "Paint the porch");
    await user.click(
      screen.getByRole("button", { name: "Remove Build the shed from step 1" }),
    );
    await user.click(screen.getByRole("button", { name: "Save the list" }));

    await waitFor(() =>
      expect(posted).toEqual({
        steps: [{ text: "Paint the porch", item_ids: [] }],
      }),
    );
    await waitFor(() =>
      expect(region("Priorities")).toHaveTextContent("Paint the porch"),
    );
    expect(region("Priorities")).not.toHaveTextContent("Get the shed going");
  });

  it("adds an open project to a step from one select, leaving closed ones out", async () => {
    let posted: CreatePriorityListRequest | undefined;
    const tracker = makeTracker();
    tracker.items.push(
      makeItem({
        id: IDS.fence,
        type: "project",
        title: "Fix the fence",
        parent_id: null,
      }),
      makeItem({
        id: "10000000-0000-0000-0000-0000000000aa",
        type: "project",
        title: "Paint the porch",
        parent_id: null,
        status: "done",
        state: "done",
      }),
    );
    serveWork({ tracker });
    server.use(
      http.post("/api/v1/work/priority-lists", async ({ request }) => {
        posted = (await request.json()) as CreatePriorityListRequest;
        return HttpResponse.json({}, { status: 201 });
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(<WorkPage />);

    await user.click(
      await screen.findByRole("button", { name: "Write a new list" }),
    );
    const add = await screen.findByLabelText("Add a project to step 1");
    const choices = within(add)
      .getAllByRole("option")
      .map((o) => o.textContent);
    expect(choices).toEqual(["Add a project", "Fix the fence"]);

    await user.selectOptions(add, "Fix the fence");
    expect(
      screen.getByRole("button", { name: "Remove Fix the fence from step 1" }),
    ).toBeInTheDocument();
    expect(screen.queryByLabelText("Add a project to step 1")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Save the list" }));
    await waitFor(() =>
      expect(posted).toEqual({
        steps: [
          { text: "Get the shed going", item_ids: [IDS.shed, IDS.fence] },
        ],
      }),
    );
  });

  it("files a capture from the daily notice as a task under a project", async () => {
    let filed: FileCaptureRequest | undefined;
    serveWork({ firstView: makeFirstView({ captures: [CAPTURE] }) });
    server.use(
      http.post(
        "/api/v1/work/captures/:id/file",
        async ({ request, params }) => {
          expect(params.id).toBe(CAPTURE.id);
          filed = (await request.json()) as FileCaptureRequest;
          serveWork();
          return HttpResponse.json("new-id", { status: 201 });
        },
      ),
    );
    const user = userEvent.setup();
    renderWithProviders(<WorkPage />);

    const captured = await screen.findByRole("region", { name: "Captured" });
    expect(captured).toHaveTextContent("Call the roofer about gutters");
    expect(captured).toHaveTextContent("Captured Dec 9");
    await user.click(within(captured).getByRole("button", { name: "File it" }));
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByLabelText("File as")).toHaveValue("");
    expect(within(dialog).getByLabelText("Title")).toHaveValue(
      "Call the roofer about gutters",
    );
    const save = within(dialog).getByRole("button", {
      name: "File the capture",
    });
    expect(save).toBeDisabled();
    await user.selectOptions(
      within(dialog).getByLabelText("Project"),
      "Build the shed",
    );
    await user.click(save);

    await waitFor(() =>
      expect(filed).toEqual({
        type: "task",
        title: "Call the roofer about gutters",
        parent_id: IDS.shed,
      }),
    );
    await waitFor(() =>
      expect(screen.queryByRole("region", { name: "Captured" })).toBeNull(),
    );
  });

  it("files a capture onto an existing item", async () => {
    let filed: FileCaptureRequest | undefined;
    serveWork({ firstView: makeFirstView({ captures: [CAPTURE] }) });
    server.use(
      http.post("/api/v1/work/captures/:id/file", async ({ request }) => {
        filed = (await request.json()) as FileCaptureRequest;
        return HttpResponse.json(IDS.roof, { status: 201 });
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(<WorkPage />);

    const captured = await screen.findByRole("region", { name: "Captured" });
    await user.click(within(captured).getByRole("button", { name: "File it" }));
    const dialog = screen.getByRole("dialog");
    await user.selectOptions(
      within(dialog).getByLabelText("File as"),
      "Shed roof",
    );
    expect(within(dialog).queryByLabelText("Title")).toBeNull();
    expect(within(dialog).queryByLabelText("Project")).toBeNull();
    await user.click(
      within(dialog).getByRole("button", { name: "File the capture" }),
    );
    await waitFor(() => expect(filed).toEqual({ item_id: IDS.roof }));
  });

  it("dismisses a capture only with a reason", async () => {
    let dismissed: DismissCaptureRequest | undefined;
    serveWork({ firstView: makeFirstView({ captures: [CAPTURE] }) });
    server.use(
      http.post("/api/v1/work/captures/:id/dismiss", async ({ request }) => {
        dismissed = (await request.json()) as DismissCaptureRequest;
        return HttpResponse.json(CAPTURE.id);
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(<WorkPage />);

    const captured = await screen.findByRole("region", { name: "Captured" });
    await user.click(within(captured).getByRole("button", { name: "Dismiss" }));
    const dialog = screen.getByRole("dialog");
    const save = within(dialog).getByRole("button", {
      name: "Dismiss the capture",
    });
    expect(save).toBeDisabled();
    await user.type(
      within(dialog).getByLabelText(/^Reason/),
      "The gutters are fine",
    );
    await user.click(save);
    await waitFor(() =>
      expect(dismissed).toEqual({ reason: "The gutters are fine" }),
    );
  });

  it("shows no Captured section when nothing waits to be filed", async () => {
    serveWork();
    renderWithProviders(<WorkPage />);

    await screen.findByText("Get the shed going");
    expect(screen.queryByRole("region", { name: "Captured" })).toBeNull();
  });
});
