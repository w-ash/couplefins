import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import { HttpResponse, http } from "msw";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import type { RecordResponse } from "@/api/generated/model";
import { UndoToastProvider } from "@/components/UndoToast";
import { listRead } from "@/test/home/builders";
import {
  decisionRecord,
  IDS,
  phaseRecord,
  projectRecord,
  taskRecord,
} from "@/test/home/record-builders";
import { server } from "@/test/server";
import { createTestQueryClient } from "@/test/test-utils";
import { RecordPage } from "./RecordPage";
import type { RecordLink } from "./record";
import { RecordWriteProvider } from "./useRecordWrite";

function setup(record: RecordResponse | null, link: RecordLink) {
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
  render(
    <QueryClientProvider client={createTestQueryClient()}>
      <MemoryRouter>
        <UndoToastProvider>
          <RecordWriteProvider>
            <RecordPage link={link} />
          </RecordWriteProvider>
        </UndoToastProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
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
    // The crumb names the project, so no field repeats it.
    expect(screen.queryByText("Project")).toBeNull();
  });

  it("lays the fields out as one row of facts, then the work, without the list the work shows", async () => {
    setup(projectRecord(), { kind: "project", id: IDS.project });
    await screen.findByRole("heading", { level: 1, name: "Roof" });
    expect(crumb()).toHaveTextContent(/^Projects$/);
    const facts = screen.getByText("Who").closest("dl")?.parentElement;
    expect(facts).toHaveClass("flex", "flex-wrap");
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
    await screen.findByRole("heading", { level: 1, name: "Before move-in" });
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
