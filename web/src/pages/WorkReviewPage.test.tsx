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

  it("undoes an agent change, and shows both values when it was changed since", async () => {
    serveWork({ agent: [paused] });
    server.use(
      http.post("/api/v1/work/changes/:id/undo", () =>
        HttpResponse.json({
          undone: false,
          agent_value: "3",
          current_value: "9",
          restored_value: null,
        }),
      ),
    );
    const user = userEvent.setup();
    renderWithProviders(<WorkReviewPage />);

    const agent = await card("Agent changes on your items");
    const row = (await within(agent).findByText("Supplier lead time")).closest(
      "li",
    ) as HTMLElement;
    expect(row).toHaveTextContent("Lead time (days): 3");
    expect(row).toHaveTextContent(
      "checker (self-declared: lead-times) · quote",
    );
    await user.click(within(row).getByRole("button", { name: "Undo" }));
    await waitFor(() =>
      expect(row).toHaveTextContent("The agent set 3; it is now 9."),
    );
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
});
