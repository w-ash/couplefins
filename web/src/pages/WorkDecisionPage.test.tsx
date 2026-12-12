import { HttpResponse, http } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import type { ChooseRequest, ItemStatus } from "@/api/generated/model";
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
  makeRoofCosts,
  makeTracker,
  serveWork,
  trackerDown,
} from "@/test/work-fixtures";
import { makeVisualTracker, V } from "@/test/work-visual-fixtures";
import { WorkDecisionPage } from "./WorkDecisionPage";

function renderDecision(id: string = IDS.roof) {
  return renderRoute(<WorkDecisionPage />, {
    path: "/work/decisions/:id",
    url: `/work/decisions/${id}`,
  });
}

/** Each cell of a table row, as shown. */
function cells(row: HTMLElement): string[] {
  return within(row)
    .getAllByRole("cell")
    .map((c) => c.textContent ?? "");
}

/** The tracker after Metal roof was chosen: its work is on, the rest dropped. */
function chosenTracker() {
  const tracker = makeTracker();
  const states: Record<string, [ItemStatus, string]> = {
    [IDS.roof]: ["final", "final"],
    [IDS.metal]: ["decided", "decided"],
    [IDS.shingle]: ["dropped", "dropped"],
    [IDS.sheets]: ["open", "ready"],
    [IDS.shingles]: ["dropped", "dropped"],
  };
  tracker.items = tracker.items.map((i) =>
    states[i.id]
      ? { ...i, status: states[i.id][0], state: states[i.id][1] }
      : i,
  );
  return tracker;
}

describe("WorkDecisionPage", () => {
  beforeEach(() => {
    useIdentityStore.setState({ currentPersonId: ALICE_ID });
  });

  it("puts Choose right after Options, before the costs and tree", async () => {
    serveWork();
    renderDecision();

    const options = await screen.findByRole("region", { name: "Options" });
    const choose = screen.getByRole("region", { name: "Choose" });
    const costs = await screen.findByRole("region", { name: "Costs" });
    const follows = Node.DOCUMENT_POSITION_FOLLOWING;
    expect(options.compareDocumentPosition(choose) & follows).toBeTruthy();
    expect(choose.compareDocumentPosition(costs) & follows).toBeTruthy();
  });

  it("shows the options, each option's work, decide-by, and the fallback", async () => {
    serveWork();
    renderDecision();

    expect(
      await screen.findByRole("heading", { name: "Shed roof" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/Decide by Dec 15/)).toHaveTextContent(
      "Fallback Shingle roof",
    );
    const options = screen.getByRole("region", { name: "Options" });
    expect(options).toHaveTextContent("Metal roof");
    expect(within(options).getByText("Fallback")).toBeInTheDocument();
    expect(
      screen.getByRole("list", { name: "Work for Metal roof" }),
    ).toHaveTextContent("Order metal sheets");
  });

  it("says who decides an open decision, and who decided a settled one", async () => {
    serveWork();
    const { unmount } = renderDecision();
    expect(await screen.findByText(/Decide by Dec 15/)).toHaveTextContent(
      "Either of us decides",
    );
    unmount();

    serveWork({
      tracker: chosenTracker(),
      history: [
        makeChange({
          record_id: IDS.roof,
          old_value: "open",
          new_value: "final",
        }),
      ],
    });
    renderDecision();
    expect(await screen.findByText(/Decided by Alice/)).toBeInTheDocument();
    expect(screen.queryByText(/decides/)).toBeNull();
  });

  it("says an imported decision's decider was not recorded", async () => {
    const tracker = chosenTracker();
    tracker.items = tracker.items.map((i) =>
      i.id === IDS.roof ? { ...i, decided_by: "not_recorded" } : i,
    );
    serveWork({
      tracker,
      history: [
        makeChange({
          record_id: IDS.roof,
          actor_kind: "import",
          person_id: null,
          channel: "import",
          old_value: null,
          new_value: "final",
        }),
      ],
    });
    renderDecision();
    expect(await screen.findByText(/Decider not recorded/)).toBeInTheDocument();
    expect(screen.queryByText(/Either of us/)).toBeNull();
  });

  it("records a choice with a why; the chosen work turns on and the rest drops", async () => {
    let chosen: ChooseRequest | undefined;
    serveWork();
    server.use(
      http.post("/api/v1/work/decisions/:id/choose", async ({ request }) => {
        chosen = (await request.json()) as ChooseRequest;
        serveWork({
          tracker: chosenTracker(),
          history: [
            makeChange({
              record_id: IDS.roof,
              old_value: "open",
              new_value: "final",
              why: "Lasts longer",
            }),
          ],
        });
        return HttpResponse.json(IDS.roof);
      }),
    );
    const user = userEvent.setup();
    renderDecision();

    await user.click(await screen.findByRole("radio", { name: "Metal roof" }));
    const record = screen.getByRole("button", { name: "Record the choice" });
    expect(record).toBeDisabled();
    await user.type(screen.getByLabelText(/^Why/), "Lasts longer");
    await user.click(record);

    await waitFor(() =>
      expect(chosen).toEqual({
        option_ids: [IDS.metal],
        outcome: null,
        why: "Lasts longer",
      }),
    );
    expect(await screen.findByText("Recorded: Metal roof")).toBeInTheDocument();
    await waitFor(() =>
      expect(
        screen.getByRole("list", { name: "Work for Metal roof" }),
      ).toHaveTextContent("Ready"),
    );
    expect(
      screen.getByRole("list", { name: "Work for Shingle roof" }),
    ).toHaveTextContent("Dropped");
    const history = screen.getByRole("region", { name: "History" });
    expect(history).toHaveTextContent("Alice");
    expect(history).toHaveTextContent("Lasts longer");
    expect(history).toHaveTextContent("Status: Open → Final");
  });

  it("confirms a decided decision or reopens it, each with a why", async () => {
    const tracker = makeTracker();
    tracker.items = tracker.items.map((i) =>
      i.id === IDS.roof ? { ...i, status: "decided", state: "decided" } : i,
    );
    serveWork({ tracker });
    let confirmed = false;
    server.use(
      http.post("/api/v1/work/decisions/:id/confirm", () => {
        confirmed = true;
        return HttpResponse.json(IDS.roof);
      }),
    );
    const user = userEvent.setup();
    renderDecision();

    const settle = await screen.findByRole("region", {
      name: "Confirm or reopen",
    });
    const confirm = within(settle).getByRole("button", { name: "Confirm" });
    expect(confirm).toBeDisabled();
    expect(
      within(settle).getByRole("button", { name: "Reopen" }),
    ).toBeDisabled();
    await user.type(within(settle).getByLabelText(/^Why/), "Agreed at dinner");
    await user.click(confirm);
    await waitFor(() => expect(confirmed).toBe(true));
  });

  it("shows each option's cost lines and their sum, labeled with the snapshot's date", async () => {
    serveWork({ costs: makeRoofCosts() });
    renderDecision();

    const costs = await screen.findByRole("region", { name: "Costs" });
    expect(
      within(costs).getByText("From the plan model, as of Dec 1, 2026"),
    ).toBeInTheDocument();
    const metal = within(costs).getByRole("table", {
      name: "Cost lines for Metal roof",
    });
    expect(
      within(metal)
        .getAllByRole("columnheader")
        .map((h) => h.textContent),
    ).toEqual(["Metal roof", "Low", "High", "Committed", "Forecast"]);
    const sheets = within(metal).getByRole("row", { name: /Metal sheets/ });
    expect(cells(sheets)).toEqual(["$1,200.00", "$1,800.00", "—", "$1,500.00"]);
    const flashing = within(metal).getByRole("row", { name: /Flashing kit/ });
    expect(cells(flashing)).toEqual([
      "$150.00",
      "$250.00",
      "$180.00",
      "$200.00",
    ]);
    const sum = within(metal).getByRole("row", { name: /Sum/ });
    expect(cells(sum)).toEqual([
      "$1,350.00",
      "$2,050.00",
      "$180.00",
      "$1,700.00",
    ]);
    expect(within(metal).queryByText("Dropped")).not.toBeInTheDocument();
  });

  it("keeps a dropped option's lines, marked", async () => {
    serveWork({ tracker: chosenTracker(), costs: makeRoofCosts() });
    renderDecision();

    const shingle = await screen.findByRole("table", {
      name: "Cost lines for Shingle roof",
    });
    expect(within(shingle).getByText("Dropped")).toBeInTheDocument();
    expect(
      cells(within(shingle).getByRole("row", { name: /Shingle bundles/ })),
    ).toEqual(["$900.00", "$1,100.00", "—", "—"]);
    expect(within(shingle).queryByRole("row", { name: /Sum/ })).toBeNull();
  });

  it("shows a dash, not zero, in a sum whose lines are all empty", async () => {
    const costs = makeRoofCosts();
    costs.groups[0].lines = costs.groups[0].lines.map((l) => ({
      ...l,
      committed: null,
    }));
    costs.groups[0].committed = "0";
    serveWork({ costs });
    renderDecision();

    const metal = await screen.findByRole("table", {
      name: "Cost lines for Metal roof",
    });
    expect(cells(within(metal).getByRole("row", { name: /Sum/ }))).toEqual([
      "$1,350.00",
      "$2,050.00",
      "—",
      "$1,700.00",
    ]);
  });

  it("says so when the plan model has sent no figures yet", async () => {
    serveWork();
    renderDecision();

    const costs = await screen.findByRole("region", { name: "Costs" });
    expect(costs).toHaveTextContent("No figures from the plan model yet.");
    expect(costs).not.toHaveTextContent("as of");
  });

  it("draws a pick-any decision as a tree: each option with its work and state", async () => {
    serveWork({ tracker: makeVisualTracker() });
    renderDecision(V.beds);
    const tree = await screen.findByRole("img", {
      name: "Tree of Garden beds",
    });
    for (const [title, type, state] of [
      ["Garden beds", "Decision", "Open"],
      ["Raised beds", "Option", "Decided"],
      ["Herb spiral", "Option", "Waits on a choice"],
      ["Small pond", "Option", "Dropped"],
      ["Build the beds", "Task", "Ready"],
      ["Gather stones", "Task", "Waits on a choice"],
      ["Dig the pond", "Task", "Dropped"],
    ]) {
      expect(
        within(tree).getByRole("link", { name: `${title}, ${type}, ${state}` }),
      ).toBeInTheDocument();
    }
    const edge = (from: string, to: string) =>
      tree.querySelector(`[data-edge][data-from="${from}"][data-to="${to}"]`);
    for (const [option, work] of [
      [V.raised, V.build],
      [V.spiral, V.stones],
      [V.pond, V.dig],
    ]) {
      expect(edge(V.beds, option)).toHaveAttribute("data-kind", "option");
      expect(edge(option, work)).toHaveAttribute("data-kind", "parent");
      expect(edge(option, work)).toHaveAttribute("data-broken", "false");
    }
  });

  it("says so when no decision has the id", async () => {
    serveWork();
    renderDecision("missing");
    expect(
      await screen.findByRole("heading", { name: "No such decision" }),
    ).toBeInTheDocument();
  });

  it("shows the load error, then the decision after Try Again", async () => {
    serveWork();
    server.use(trackerDown());
    renderDecision();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "An unexpected error occurred",
    );
    serveWork();
    await userEvent
      .setup()
      .click(screen.getByRole("button", { name: "Try Again" }));
    expect(
      await screen.findByRole("heading", { level: 1, name: "Shed roof" }),
    ).toBeInTheDocument();
  });
});
