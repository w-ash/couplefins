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
  makeLine,
  makeTracker,
  serveWork,
} from "@/test/work-fixtures";
import { WorkPage } from "./WorkPage";

const CAPTURE: CaptureOut = {
  id: "70000000-0000-0000-0000-000000000001",
  text: "Call the roofer about gutters",
  captured_at: "2026-12-09T15:00:00Z",
};

function region(name: string): HTMLElement;
function region(name: string, present: false): HTMLElement | null;
function region(name: string, present = true): HTMLElement | null {
  return present
    ? screen.getByRole("region", { name })
    : screen.queryByRole("region", { name });
}

describe("WorkPage", () => {
  beforeEach(() => {
    useIdentityStore.setState({ currentPersonId: ALICE_ID });
  });

  it("leads with what needs the reader, then decisions, then the projects", async () => {
    serveWork();
    renderWithProviders(<WorkPage />);

    const needs = await screen.findByRole("region", { name: "Needs you" });
    const order = screen
      .getAllByRole("region")
      .map((r) => r.getAttribute("aria-labelledby"));
    expect(order.slice(0, 4)).toEqual([
      "work-needs-you",
      "work-decide",
      "work-projects",
      "work-waiting",
    ]);
    expect(region("Firm dues", false)).toBeNull();
    expect(screen.getByText("None recorded: firm dues.")).toBeInTheDocument();

    expect(needs).toHaveTextContent("Build the shed · Due Dec 20");
    expect(needs).toHaveTextContent(
      "Finish date Dec 8 passed. Still on? New date?",
    );
    expect(needs).toHaveTextContent("checker · photo · Dec 9");
    expect(within(needs).getByText("Late")).toBeInTheDocument();
    expect(within(needs).queryByText("Ready")).toBeNull();
    expect(
      within(needs).getByRole("link", { name: "After: Shed roof" }),
    ).toHaveAttribute("href", `/work/decisions/${IDS.roof}`);

    const decide = region("To decide");
    expect(decide).toHaveTextContent("Decide by Dec 15 · 2 tasks wait on it");
    expect(decide).toHaveTextContent("1 more waits on other items");
    expect(within(decide).queryByText("Gate colour")).toBeNull();
    await userEvent.click(
      within(decide).getByRole("button", { name: "Ours to decide (1)" }),
    );
    expect(within(decide).getByText("Gate colour")).toBeInTheDocument();

    const projects = region("Projects");
    expect(projects).toHaveTextContent("Get the shed going");
    expect(projects).toHaveTextContent("1 of 4 tasks done");
    expect(projects).toHaveTextContent(
      "Not started · Not known: 1 task has no date",
    );
    expect(
      within(projects).getByRole("link", { name: "Fix the fence" }),
    ).toHaveAttribute("href", `/work/projects/${IDS.fence}`);
    expect(
      within(projects).getByRole("button", { name: "Add a project" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Projects follow Alice's priority list of Dec 9."),
    ).toBeInTheDocument();
    expect(region("Waiting on others")).toHaveTextContent(
      "Waits on Oak Fence Co, asked Dec 1",
    );
    expect(screen.getByRole("link", { name: "Views" })).toHaveAttribute(
      "href",
      "/work/map",
    );
  });

  it("shows a bar only once a project has a done task", async () => {
    serveWork();
    renderWithProviders(<WorkPage />);
    const projects = await screen.findByRole("region", { name: "Projects" });
    const fence = within(projects)
      .getByRole("link", { name: "Fix the fence" })
      .closest("li") as HTMLElement;
    expect(fence).toHaveTextContent(
      "Not started · Not known: 1 task has no date",
    );
    expect(fence).not.toHaveTextContent("done");
    const shed = within(projects)
      .getByRole("link", { name: "Build the shed" })
      .closest("li") as HTMLElement;
    expect(shed).toHaveTextContent("1 of 4 tasks done");
  });

  it("opens the Done projects from one line under Projects", async () => {
    serveWork();
    renderWithProviders(<WorkPage />);
    const projects = await screen.findByRole("region", { name: "Projects" });
    expect(
      within(projects).queryByRole("link", { name: "Agree the house rules" }),
    ).toBeNull();
    await userEvent.click(
      within(projects).getByRole("button", { name: "Finished and agreed (1)" }),
    );
    expect(
      within(projects).getByRole("link", { name: "Agree the house rules" }),
    ).toHaveAttribute(
      "href",
      "/work/projects/10000000-0000-0000-0000-00000000000a",
    );
    expect(projects).toHaveTextContent("3 decisions · 1 task");
  });

  it("opens and closes a section's hidden lines in place", async () => {
    serveWork();
    renderWithProviders(<WorkPage />);
    const needs = within(
      await screen.findByRole("region", { name: "Needs you" }),
    );

    expect(needs.getAllByRole("listitem")).toHaveLength(5);
    expect(needs.queryByText("Extra job 6")).not.toBeInTheDocument();
    const button = needs.getByRole("button", { name: "Show 2 more" });
    expect(button).toHaveAttribute("aria-expanded", "false");

    await userEvent.click(button);
    expect(needs.getAllByRole("listitem")).toHaveLength(7);
    expect(needs.getByText("Extra job 6")).toBeInTheDocument();

    await userEvent.click(needs.getByRole("button", { name: "Show fewer" }));
    expect(needs.getAllByRole("listitem")).toHaveLength(5);
  });

  it("marks a task done in one tap, and undoes it", async () => {
    let patched: unknown;
    let undone = "";
    serveWork();
    server.use(
      http.patch("/api/v1/work/items/:id", async ({ request }) => {
        patched = await request.json();
        return HttpResponse.json(IDS.pad);
      }),
      http.post("/api/v1/work/items/:id/undo-done", ({ params }) => {
        undone = params.id as string;
        return HttpResponse.json({ status: "open", reopened: true });
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(<WorkPage />);

    await user.click(
      await screen.findByRole("button", { name: "Done: Pour the pad" }),
    );
    await waitFor(() =>
      expect(patched).toEqual({
        changes: { status: "done" },
        expect: { status: "open" },
        why: "Marked done on the Work page",
      }),
    );
    const notice = await screen.findByRole("status");
    expect(notice).toHaveTextContent("Marked done: Pour the pad.");
    // Done is gone with its line, so focus waits on Undo, then on Close.
    const undo = within(notice).getByRole("button", { name: "Undo" });
    expect(undo).toHaveFocus();
    await user.click(undo);
    await waitFor(() =>
      expect(notice).toHaveTextContent("Pour the pad is open again."),
    );
    expect(within(notice).getByRole("button", { name: "Close" })).toHaveFocus();
    expect(undone).toBe(IDS.pad);
    expect(
      within(region("To decide")).queryByRole("button", { name: /^Done/ }),
    ).toBeNull();
  });

  it("offers Yes and No on a proposal in Needs you", async () => {
    serveWork({
      firstView: makeFirstView({
        needs_you: [
          makeLine({
            title: "Clean the gutters",
            status: "proposed",
            meta: "Say yes or no",
            badge: "Proposed",
            can_mark_done: false,
            can_answer: true,
          }),
        ],
      }),
    });
    renderWithProviders(<WorkPage />);

    const needs = await screen.findByRole("region", { name: "Needs you" });
    for (const answer of ["Yes", "No"]) {
      expect(
        within(needs).getByRole("button", {
          name: `${answer}: Clean the gutters`,
        }),
      ).toBeInTheDocument();
    }
    expect(within(needs).queryByRole("button", { name: /^Done/ })).toBeNull();
  });

  it("shows no ref", async () => {
    serveWork();
    const { container } = renderWithProviders(<WorkPage />);
    await screen.findByRole("region", { name: "Needs you" });
    expect(container.textContent).not.toMatch(/\bW-\d+/);
  });

  it("links the count of agent changes to the review page", async () => {
    serveWork();
    renderWithProviders(<WorkPage />);

    const link = await screen.findByRole("link", {
      name: /2 agent changes on your items/,
    });
    expect(link).not.toHaveTextContent("held");
    expect(link).toHaveAttribute("href", "/work/review");
  });

  it("shows the agent changes in the server's words", async () => {
    const line =
      "Agent changes on your items: Sort the tracker into phases · 40 changes by planner; and 2 more";
    serveWork({
      firstView: makeFirstView({ agent_changes: 42, agent_line: line }),
    });
    renderWithProviders(<WorkPage />);

    const link = await screen.findByRole("link", { name: new RegExp(line) });
    expect(link).toHaveAttribute("href", "/work/review");
  });

  it("folds empty sections into one line, and offers a first list", async () => {
    serveWork({
      firstView: makeFirstView({
        needs_you: [],
        to_decide: [],
        ours_to_decide: [],
        blocked_decisions: null,
        waiting: [],
        priority_list: null,
        priority_note: "No priority list orders the projects yet.",
        none_recorded:
          "None recorded: work for you, decisions for you, waits on others, firm dues.",
        imported: "3 statuses come from the import of Dec 11, not yet checked.",
        agent_changes: 0,
        agent_line: null,
      }),
    });
    renderWithProviders(<WorkPage />);

    expect(
      await screen.findByText(
        "None recorded: work for you, decisions for you, waits on others, firm dues.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "3 statuses come from the import of Dec 11, not yet checked.",
      ),
    ).toBeInTheDocument();
    for (const name of ["Needs you", "To decide", "Waiting on others"]) {
      expect(region(name, false)).toBeNull();
    }
    expect(
      screen.getByRole("button", { name: "Write one" }),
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
            projects: [{ heading: "Paint the porch", projects: [] }],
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
      expect(region("Projects")).toHaveTextContent("Paint the porch"),
    );
    expect(region("Projects")).not.toHaveTextContent("Get the shed going");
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
        resolved: true,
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

  it("folds the other person's captures behind one line, each marked theirs", async () => {
    let filed: string | undefined;
    serveWork({
      firstView: makeFirstView({
        others_captures: {
          line: "1 of Bob's to file",
          whose: "Bob's",
          captures: [CAPTURE],
        },
      }),
    });
    server.use(
      http.post("/api/v1/work/captures/:id/file", ({ params }) => {
        filed = params.id as string;
        return HttpResponse.json(IDS.roof, { status: 201 });
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(<WorkPage />);

    const captured = await screen.findByRole("region", { name: "Captured" });
    expect(captured).not.toHaveTextContent("Call the roofer about gutters");
    const line = within(captured).getByRole("button", {
      name: "1 of Bob's to file",
    });
    expect(line).toHaveAttribute("aria-expanded", "false");
    await user.click(line);
    expect(captured).toHaveTextContent("Bob's · Captured Dec 9");
    await user.click(within(captured).getByRole("button", { name: "File it" }));
    const dialog = screen.getByRole("dialog");
    await user.selectOptions(
      within(dialog).getByLabelText("File as"),
      "Shed roof",
    );
    await user.click(
      within(dialog).getByRole("button", { name: "File the capture" }),
    );
    await waitFor(() => expect(filed).toBe(CAPTURE.id));
  });

  it("undoes a filing or dismissal made for the other person", async () => {
    let undone: string | undefined;
    serveWork({
      firstView: makeFirstView({
        handled_captures: [
          {
            id: CAPTURE.id,
            text: CAPTURE.text,
            change_id: "80000000-0000-0000-0000-000000000001",
            words: "Bob filed it onto Shed roof · Dec 10",
          },
        ],
      }),
    });
    server.use(
      http.post("/api/v1/work/changes/:id/undo", ({ params }) => {
        undone = params.id as string;
        return HttpResponse.json({ undone: false });
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(<WorkPage />);

    const captured = await screen.findByRole("region", { name: "Captured" });
    expect(captured).toHaveTextContent("Bob filed it onto Shed roof · Dec 10");
    await user.click(within(captured).getByRole("button", { name: "Undo" }));
    await waitFor(() =>
      expect(undone).toBe("80000000-0000-0000-0000-000000000001"),
    );
    expect(
      await within(captured).findByText(/changed since, so nothing was undone/),
    ).toBeInTheDocument();
  });

  it("shows no Captured section when nothing waits to be filed", async () => {
    serveWork();
    renderWithProviders(<WorkPage />);

    await screen.findByRole("region", { name: "Needs you" });
    expect(screen.queryByRole("region", { name: "Captured" })).toBeNull();
  });
});
