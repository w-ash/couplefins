import { HttpResponse, http } from "msw";
import { describe, expect, it } from "vitest";
import type { SettleRequest } from "@/api/generated/model";
import { server } from "@/test/server";
import {
  renderWithProviders,
  screen,
  userEvent,
  waitFor,
  within,
} from "@/test/test-utils";
import {
  makeChange,
  makeFirstView,
  makeLine,
  serveWork,
} from "@/test/work-fixtures";
import { WorkReviewPage } from "./WorkReviewPage";

const agentChange = {
  actor_kind: "agent" as const,
  person_id: null,
  for_person_id: null,
  token_name: "checker",
  channel: "mcp" as const,
};

const heldTitle = makeChange({
  ...agentChange,
  id: "70000000-0000-0000-0000-000000000001",
  field: "title",
  old_value: "Pour the pad",
  new_value: "Level the pad",
  why: "Renamed in the builder's mail",
  source: "builder's mail",
  state: "held",
});

const heldStale = makeChange({
  ...agentChange,
  id: "70000000-0000-0000-0000-000000000002",
  field: "status",
  value_read: "open",
  old_value: "on_hold",
  new_value: "done",
  why: "Photo of the pad",
  source: "photo",
  state: "held",
});

const paused = makeChange({
  ...agentChange,
  id: "70000000-0000-0000-0000-000000000003",
  field: "lead_time_days",
  old_value: null,
  new_value: "3",
  why: "Supplier lead time",
  source: "quote",
  agent_label: "lead-times",
});

function card(name: string) {
  return screen.findByRole("region", { name });
}

describe("WorkReviewPage", () => {
  it("lists held changes with their source, and a stale one with both values", async () => {
    serveWork({ held: [heldTitle, heldStale] });
    renderWithProviders(<WorkReviewPage />);

    const held = await card("Held for you");
    await waitFor(() =>
      expect(held).toHaveTextContent("Title: Pour the pad → Level the pad"),
    );
    expect(held).toHaveTextContent("checker · builder's mail · Dec 9");
    const stale = within(held)
      .getByText("Photo of the pad")
      .closest("li") as HTMLElement;
    expect(stale).toHaveTextContent("The agent read Open; it is now On hold.");
    const fresh = within(held)
      .getByText("Renamed in the builder's mail")
      .closest("li") as HTMLElement;
    expect(fresh).not.toHaveTextContent("Changed since the agent read it");
  });

  it("applies or refuses a held change", async () => {
    const settled: Record<string, SettleRequest> = {};
    serveWork({ held: [heldTitle, heldStale] });
    server.use(
      http.post(
        "/api/v1/work/changes/:id/settle",
        async ({ request, params }) => {
          settled[params.id as string] =
            (await request.json()) as SettleRequest;
          return HttpResponse.json(makeChange({ state: "settled" }));
        },
      ),
    );
    const user = userEvent.setup();
    renderWithProviders(<WorkReviewPage />);

    const held = await card("Held for you");
    const fresh = (
      await within(held).findByText("Renamed in the builder's mail")
    ).closest("li") as HTMLElement;
    await user.click(within(fresh).getByRole("button", { name: "Apply" }));
    const stale = within(held)
      .getByText("Photo of the pad")
      .closest("li") as HTMLElement;
    await user.click(within(stale).getByRole("button", { name: "Refuse" }));
    await waitFor(() =>
      expect(settled).toEqual({
        [heldTitle.id]: { apply: true },
        [heldStale.id]: { apply: false },
      }),
    );
  });

  it("shows an item an agent added as one change, and undoes it in one step", async () => {
    const made = (field: string, new_value: string, id: number) =>
      makeChange({
        ...agentChange,
        id: `70000000-0000-0000-0000-00000000001${id}`,
        field,
        old_value: null,
        new_value,
        why: "From the builder's list",
        source: "builder's mail",
      });
    serveWork({
      agent: [
        {
          id: "70000000-0000-0000-0000-000000000010",
          made: true,
          changes: [
            made("ref", "W-9", 0),
            made("title", "Pour the pad", 1),
            made("type", "task", 2),
            made("status", "proposed", 3),
            made("notes", "", 4),
            made("lead_time_days", "3", 5),
          ],
          moved: [],
        },
      ],
    });
    const undone: string[] = [];
    server.use(
      http.post("/api/v1/work/changes/:id/undo", ({ params }) => {
        undone.push(params.id as string);
        return HttpResponse.json({ undone: true });
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(<WorkReviewPage />);

    const agent = await card("Agent changes on your items");
    const rows = await within(agent).findAllByRole("listitem");
    expect(rows).toHaveLength(1);
    expect(rows[0]).toHaveTextContent(
      "Added with Type: Task · Status: Proposed · Lead time (days): 3",
    );
    await user.click(within(rows[0]).getByRole("button", { name: "Undo" }));
    await waitFor(() =>
      expect(undone).toEqual(["70000000-0000-0000-0000-000000000010"]),
    );
  });

  it("shows both values, and no Undo, for a change made since", async () => {
    serveWork({
      agent: [
        {
          id: paused.id,
          made: false,
          changes: [paused],
          moved: [
            { field: "lead_time_days", agent_value: "3", current_value: "9" },
          ],
        },
      ],
    });
    renderWithProviders(<WorkReviewPage />);

    const agent = await card("Agent changes on your items");
    const row = (await within(agent).findByText("Supplier lead time")).closest(
      "li",
    ) as HTMLElement;
    expect(row).toHaveTextContent("Lead time (days): 3");
    expect(row).toHaveTextContent(
      "checker (self-declared: lead-times) · quote",
    );
    expect(row).toHaveTextContent("Changed since");
    expect(row).toHaveTextContent("The agent set 3; it is now 9.");
    expect(within(row).queryByRole("button", { name: "Undo" })).toBeNull();
  });

  it("says when nothing waits", async () => {
    serveWork();
    renderWithProviders(<WorkReviewPage />);
    expect(
      await screen.findByText("Nothing is held for you."),
    ).toBeInTheDocument();
    expect(
      screen.getByText("No agent has changed your items."),
    ).toBeInTheDocument();
  });

  it("says it is loading, not that nothing is held, until the list arrives", async () => {
    serveWork({ held: [] });
    server.use(http.get("/api/v1/work/held", () => new Promise(() => {})));
    renderWithProviders(<WorkReviewPage />);

    const held = await card("Held for you");
    expect(held).toHaveTextContent("Loading held changes...");
    expect(held).not.toHaveTextContent("Nothing is held for you.");
  });

  it("answers a proposal for the reader with Yes or No, and undoes the answer", async () => {
    const proposal = makeLine({
      id: "70000000-0000-0000-0000-000000000009",
      title: "Clean the gutters",
      status: "proposed",
      meta: "Say yes or no",
      badge: "Proposed",
      can_mark_done: false,
      can_answer: true,
    });
    serveWork({
      firstView: makeFirstView({ needs_you: [makeLine(), proposal] }),
    });
    const sent: unknown[] = [];
    server.use(
      http.patch("/api/v1/work/items/:id", async ({ request }) => {
        sent.push(await request.json());
        return HttpResponse.json(proposal.id);
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(<WorkReviewPage />);

    const proposed = await card("Proposed for you");
    await waitFor(() =>
      expect(proposed).toHaveTextContent("Clean the gutters"),
    );
    expect(proposed).not.toHaveTextContent("Pour the pad");
    await user.click(
      within(proposed).getByRole("button", { name: "No: Clean the gutters" }),
    );
    const notice = await within(proposed).findByRole("status");
    expect(notice).toHaveTextContent("Said no to Clean the gutters.");
    await user.click(within(notice).getByRole("button", { name: "Undo" }));
    await waitFor(() =>
      expect(sent).toEqual([
        {
          changes: { status: "dropped" },
          expect: { status: "proposed" },
          why: "Said no on the Work page",
        },
        {
          changes: { status: "proposed" },
          expect: { status: "dropped" },
          why: "Undid an answer on the Work page",
        },
      ]),
    );
  });

  it("says yes to all from one agent after a confirm that gives the count", async () => {
    let said: unknown = null;
    serveWork({
      waiting: [{ token_name: "checker", proposals: 2, held: 3, count: 5 }],
    });
    server.use(
      http.post("/api/v1/work/review/yes-to-all", async ({ request }) => {
        said = await request.json();
        return HttpResponse.json({ said_yes: 5 });
      }),
    );
    renderWithProviders(<WorkReviewPage />);
    const section = await card("Yes to all");
    expect(section).toHaveTextContent(
      "checker: 2 proposed items and 3 held changes",
    );
    await userEvent.click(
      within(section).getByRole("button", { name: "Yes to all (5)" }),
    );
    const dialog = await screen.findByRole("dialog", {
      name: "Say yes to all 5 from checker?",
    });
    expect(said).toBeNull();
    await userEvent.click(
      within(dialog).getByRole("button", { name: "Yes to all 5" }),
    );
    await waitFor(() => expect(said).toEqual({ token_name: "checker" }));
  });

  it("names the one that failed, and says yes to none", async () => {
    serveWork({
      waiting: [{ token_name: "checker", proposals: 0, held: 1, count: 1 }],
    });
    server.use(
      http.post("/api/v1/work/review/yes-to-all", () =>
        HttpResponse.json(
          {
            error: {
              code: "VALIDATION_ERROR",
              message: "Shed: title changed since the agent asked",
            },
          },
          { status: 422 },
        ),
      ),
    );
    renderWithProviders(<WorkReviewPage />);
    const section = await card("Yes to all");
    await userEvent.click(
      within(section).getByRole("button", { name: "Yes to all (1)" }),
    );
    const dialog = await screen.findByRole("dialog");
    await userEvent.click(
      within(dialog).getByRole("button", { name: "Yes to all 1" }),
    );
    expect(
      await within(dialog).findByText(/title changed since the agent asked/),
    ).toBeInTheDocument();
  });

  it("shows no Yes to all when no agent has anything waiting", async () => {
    serveWork();
    renderWithProviders(<WorkReviewPage />);
    await card("Held for you");
    expect(screen.queryByRole("region", { name: "Yes to all" })).toBeNull();
  });
});
