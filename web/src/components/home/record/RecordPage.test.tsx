import { QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { type InitialEntry, MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { RecordResponse } from "@/api/generated/model";
import { UndoToastProvider } from "@/components/UndoToast";
import { listRead } from "@/test/home/builders";
import { IDS } from "@/test/home/items";
import {
  decisionRecord,
  phaseRecord,
  projectRecord,
  taskRecord,
} from "@/test/home/record-builders";
import { server } from "@/test/server";
import { createTestQueryClient } from "@/test/test-utils";
import { RecordPage } from "./RecordPage";
import type { RecordLink } from "./record";
import { RecordWriteProvider } from "./useRecordWrite";

const layout = vi.hoisted(() => ({ phone: false }));
vi.mock("@/hooks/useIsMobile", () => ({ useIsMobile: () => layout.phone }));
afterEach(() => {
  layout.phone = false;
});

function setup(
  record: RecordResponse | null,
  link: RecordLink,
  entry: InitialEntry = "/",
) {
  server.use(
    http.get("/api/v1/home/tasks", ({ request }) =>
      HttpResponse.json(
        listRead("tasks", {
          scope: {
            project:
              new URL(request.url).searchParams.get("project") ?? undefined,
          },
        }),
      ),
    ),
    http.get("/api/v1/home/:kind/:id", () =>
      record
        ? HttpResponse.json(record)
        : HttpResponse.json(
            { error: { code: "NOT_FOUND", message: "No such record" } },
            { status: 404 },
          ),
    ),
  );
  const client = createTestQueryClient();
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[entry]}>
        <UndoToastProvider>
          <RecordWriteProvider>
            <RecordPage link={link} />
          </RecordWriteProvider>
        </UndoToastProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return client;
}

const crumb = () => screen.getByRole("navigation", { name: "Breadcrumb" });

describe("RecordPage", () => {
  it("puts focus on the title, with a crumb that leaves out the record", async () => {
    setup(taskRecord(), { kind: "task", id: IDS.task });
    const title = await screen.findByRole("heading", {
      level: 1,
      name: taskRecord().title,
    });
    expect(title).toHaveFocus();
    expect(crumb()).toHaveTextContent(/^Projects › Roof$/);
    // The crumb names the project, and the field stays to change it.
    expect(
      screen.getByRole("button", {
        name: `Change Project: ${title.textContent}`,
      }),
    ).toBeVisible();
  });

  it("leaves out a field the crumb names where it is not edited", async () => {
    setup(taskRecord({}, { status: "done" }), { kind: "task", id: IDS.task });
    await screen.findByRole("heading", { level: 1 });
    expect(crumb()).toHaveTextContent(/Roof$/);
    expect(screen.queryByText("Project")).toBeNull();
  });

  it("keeps a field the crumb names where a save ends its editing", async () => {
    const client = setup(taskRecord(), { kind: "task", id: IDS.task });
    await screen.findByRole("heading", { level: 1 });
    const change = { name: `Change Project: ${taskRecord().title}` };
    expect(screen.getByRole("button", change)).toBeVisible();
    server.use(
      http.get("/api/v1/home/:kind/:id", () =>
        HttpResponse.json(taskRecord({}, { status: "done" })),
      ),
    );
    await act(() => client.invalidateQueries());
    expect(screen.queryByRole("button", change)).toBeNull();
    expect(screen.getByText("Project")).toBeVisible();
  });

  it("lays the fields out as facts in equal columns, then the work, without the list the work shows", async () => {
    setup(projectRecord(), { kind: "project", id: IDS.project });
    await screen.findByRole("heading", { level: 1, name: "Roof" });
    expect(crumb()).toHaveTextContent(/^Projects$/);
    const facts = screen.getByText("Who").closest("dl")?.parentElement;
    expect(facts).toHaveClass("grid");
    // The work is the project's steps, named by the page's heading.
    const steps = await screen.findByRole("table", { name: "Roof" });
    expect(within(steps).getByText("Book a start date")).toBeVisible();
    expect(screen.queryByRole("heading", { name: "Steps" })).toBeNull();
    expect(
      screen.getByRole("heading", { level: 3, name: "People and firms" }),
    ).toBeVisible();
  });

  it("adds a step only from its table's Add row, not from the header", async () => {
    setup(projectRecord(), { kind: "project", id: IDS.project });
    const steps = await screen.findByRole("table", { name: "Roof" });
    expect(screen.queryByRole("button", { name: "Add step" })).toBeNull();
    expect(
      within(steps).getAllByRole("button", { name: "Add task" }).length,
    ).toBeGreaterThan(0);
  });

  it("draws no tree on a decision's page: its options show their work, a done step filled", async () => {
    setup(decisionRecord(), { kind: "decision", id: IDS.decision });
    await screen.findByRole("heading", {
      level: 1,
      name: decisionRecord().title,
    });
    expect(screen.queryByRole("heading", { name: "Tree" })).toBeNull();
    expect(screen.queryByRole("figure")).toBeNull();
    const options = screen
      .getByRole("heading", { name: "Options" })
      .closest("section") as HTMLElement;
    const done = within(options).getByText("Book the dumpster").closest("li");
    const open = within(options).getByText("Order the shingles").closest("li");
    expect(done?.querySelector(".bg-primary")).not.toBeNull();
    expect(open?.querySelector(".bg-primary")).toBeNull();
  });

  it("shows every item of the decision's tree once, each under its parent", async () => {
    const base = decisionRecord();
    const tree = base.tree as NonNullable<RecordResponse["tree"]>;
    const node = (id: string, title: string, parent: string) => ({
      ...tree.nodes[2],
      id,
      title,
      parent_id: parent,
    });
    const step = tree.nodes[2].id;
    setup(
      decisionRecord({
        tree: {
          ...tree,
          nodes: [
            ...tree.nodes,
            node(IDS.painter, "Measure the eaves", step),
            node(IDS.attic, "Clear the gutters", IDS.decision),
          ],
        },
      }),
      { kind: "decision", id: IDS.decision },
    );
    await screen.findByRole("heading", { level: 1, name: base.title });
    const options = screen
      .getByRole("heading", { name: "Options" })
      .closest("section") as HTMLElement;
    const under = (title: string) =>
      within(options).getByText(title).closest("li")?.parentElement;
    // A step under an option's task sits one level below that task.
    expect(
      under("Measure the eaves")?.closest("li")?.previousElementSibling,
    ).toHaveTextContent("Order the shingles");
    // The decision's own work sits at the options' level.
    expect(under("Clear the gutters")).toBe(
      within(options).getByText("Cedar shakes").closest("li")?.parentElement,
    );
    expect(
      within(options).getAllByText(/Measure|Clear the gutters/),
    ).toHaveLength(2);
    // The option's rows are its count, so "2 tasks" is not shown beside it.
    expect(within(options).queryByText("2 tasks")).toBeNull();
  });

  it("gives a phase the crumb Projects", async () => {
    setup(phaseRecord(), { kind: "phase", id: IDS.phase });
    await screen.findByRole("heading", { level: 1, name: "Move-in" });
    expect(crumb()).toHaveTextContent(/^Projects$/);
  });

  it("says Not found for a record that is not there", async () => {
    setup(null, { kind: "project", id: IDS.project });
    expect(
      await screen.findByRole("heading", { name: "Not found" }),
    ).toBeVisible();
    expect(within(crumb()).queryByRole("link")).toBeNull();
  });
});

describe("RecordPage on the phone", () => {
  const TASK = `/home/tasks/${IDS.task}`;
  const back = () => screen.getByRole("link", { name: /^Back to / });

  it("shows a late task in order: title, status, Mark done, its action, its fields, Show details, its notes and lists, More", async () => {
    layout.phone = true;
    const user = userEvent.setup();
    setup(taskRecord(), { kind: "task", id: IDS.task }, TASK);
    const title = await screen.findByRole("heading", { level: 1 });
    expect(title).toHaveFocus();
    expect(screen.queryByRole("navigation", { name: "Breadcrumb" })).toBeNull();
    expect(screen.queryByRole("button", { name: /^Mark done: / })).toBeNull();
    const done = screen.getByRole("button", { name: "Mark done" });
    const action = screen.getByRole("button", { name: "Chased today" });
    expect(done).toHaveClass("bg-primary");
    expect(action).not.toHaveClass("bg-primary");
    const order = [
      title,
      screen.getByText("Late"),
      done,
      action,
      screen.getByText("Who"),
      screen.getByText("Project"),
      screen.getByRole("button", { name: "Show details" }),
      screen.getByRole("heading", { name: "Notes" }),
      screen.getByRole("heading", { name: "Comes after" }),
      screen.getByRole("button", { name: "History 4" }),
      screen.getByRole("button", { name: /^More: / }),
    ];
    for (const [i, el] of order.slice(1).entries()) {
      expect(
        order[i].compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING,
      ).toBeTruthy();
    }
    // An empty field few need waits under Show details.
    expect(screen.queryByText("Firm due")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Show details" }));
    expect(screen.getByText("Firm due")).toBeVisible();
    expect(
      screen.getByRole("button", { name: "Hide details" }),
    ).toHaveAttribute("aria-expanded", "true");
  });

  it("reads Back from the page it was opened from", async () => {
    layout.phone = true;
    setup(
      taskRecord(),
      { kind: "task", id: IDS.task },
      { pathname: TASK, state: { backTitle: "Tasks" } },
    );
    await screen.findByRole("heading", { level: 1 });
    expect(
      screen.getByRole("button", { name: "Back to Tasks" }),
    ).toHaveTextContent("Tasks");
  });

  it("goes Back from a pasted link to the last crumb, else to the menu's page", async () => {
    layout.phone = true;
    setup(taskRecord(), { kind: "task", id: IDS.task }, TASK);
    await screen.findByRole("heading", { level: 1 });
    expect(back()).toHaveAccessibleName("Back to Roof");
    expect(back()).toHaveAttribute("href", `/home/projects/${IDS.project}`);
  });

  it("puts a decision's options right under Choose, each a row whose words pick it", async () => {
    layout.phone = true;
    const user = userEvent.setup();
    setup(
      decisionRecord(),
      { kind: "decision", id: IDS.decision },
      `/home/decisions/${IDS.decision}`,
    );
    await screen.findByRole("heading", { level: 1 });
    const choose = screen.getByRole("button", { name: "Choose" });
    const options = screen.getByRole("heading", { name: "Options" });
    const firstField = screen.getByText("Who");
    expect(
      choose.compareDocumentPosition(options) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(
      options.compareDocumentPosition(firstField) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    const option = decisionRecord().options[0].title;
    await user.click(screen.getByText(option, { selector: ".line-clamp-2" }));
    expect(screen.getByRole("radio", { name: option })).toBeChecked();
  });

  it("shows a project's steps as rows, added from their Add row, not a button", async () => {
    layout.phone = true;
    setup(
      projectRecord(),
      { kind: "project", id: IDS.project },
      `/home/projects/${IDS.project}`,
    );
    await screen.findByRole("heading", { level: 1, name: "Roof" });
    expect(back()).toHaveAccessibleName("Back to Projects");
    expect(back()).toHaveAttribute("href", "/home/projects");
    const step = await screen.findByText("Book a start date", {
      selector: ".line-clamp-2",
    });
    expect(step.closest("li")).toHaveAttribute("data-row-id");
    expect(screen.queryByRole("table")).toBeNull();
    expect(screen.queryByRole("button", { name: "Add step" })).toBeNull();
    expect(
      screen.getAllByRole("button", { name: "Add task" }).length,
    ).toBeGreaterThan(0);
  });
});
