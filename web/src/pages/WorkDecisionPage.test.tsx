import { HttpResponse, http } from "msw";
import { Route, Routes } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";
import type { ChooseRequest, ItemStatus } from "@/api/generated/model";
import { useIdentityStore } from "@/lib/identity";
import { server } from "@/test/server";
import {
  renderWithProviders,
  screen,
  userEvent,
  waitFor,
  within,
} from "@/test/test-utils";
import {
  ALICE_ID,
  IDS,
  makeChange,
  makeTracker,
  serveWork,
} from "@/test/work-fixtures";
import { WorkDecisionPage } from "./WorkDecisionPage";

function renderDecision() {
  return renderWithProviders(
    <Routes>
      <Route path="/work/decisions/:id" element={<WorkDecisionPage />} />
    </Routes>,
    { routerProps: { initialEntries: [`/work/decisions/${IDS.roof}`] } },
  );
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
});
