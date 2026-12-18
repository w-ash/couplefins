import { HttpResponse, http } from "msw";
import { describe, expect, it } from "vitest";
import { UndoToastProvider } from "@/components/UndoToast";
import {
  makeChange,
  makeFirstView,
  makeLine,
  serveHome,
} from "@/test/home-fixtures";

import { server } from "@/test/server";
import {
  renderWithProviders,
  screen,
  userEvent,
  waitFor,
  within,
} from "@/test/test-utils";
import { AgentChangesPage } from "./AgentChangesPage";

const agentChange = {
  actor_kind: "agent" as const,
  person_id: null,
  for_person_id: null,
  token_name: "checker",
  channel: "mcp" as const,
};

const paused = makeChange({
  ...agentChange,
  id: "70000000-0000-0000-0000-000000000003",
  field: "lead_time_days",
  old_value: null,
  new_value: "3",
  why: "Supplier lead time",
  source: "quote",
});

function card(name: string) {
  return screen.findByRole("region", { name });
}

describe("AgentChangesPage", () => {
  it("is a menu page, with no link back to Home", async () => {
    serveHome();
    renderWithProviders(
      <UndoToastProvider>
        <AgentChangesPage />
      </UndoToastProvider>,
    );
    await screen.findByRole("heading", { level: 1, name: "Agent changes" });
    expect(screen.queryByRole("link", { name: "Home" })).toBeNull();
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
    serveHome({
      agent: [
        {
          id: "70000000-0000-0000-0000-000000000010",
          made: true,
          undoable: true,
          words: "Added with Type: Task · Lead time (days): 3",
          author: "checker",
          changes: [made("ref", "W-9", 0), made("title", "Pour the pad", 1)],
          moved: [],
        },
      ],
    });
    const undone: string[] = [];
    server.use(
      http.post("/api/v1/home/changes/:id/undo", ({ params }) => {
        undone.push(params.id as string);
        return HttpResponse.json({ undone: true });
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(
      <UndoToastProvider>
        <AgentChangesPage />
      </UndoToastProvider>,
    );

    const agent = await card("Agent changes on your items");
    const rows = await within(agent).findAllByRole("listitem");
    expect(rows).toHaveLength(1);
    expect(rows[0]).toHaveTextContent(
      "Added with Type: Task · Lead time (days): 3",
    );
    await user.click(within(rows[0]).getByRole("button", { name: "Undo" }));
    await waitFor(() =>
      expect(undone).toEqual(["70000000-0000-0000-0000-000000000010"]),
    );
  });

  it("shows both values, and no Undo, for a change made since", async () => {
    serveHome({
      agent: [
        {
          id: paused.id,
          made: false,
          undoable: true,
          words: "Lead time (days): 3",
          author: "checker (self-declared: lead-times)",
          changes: [paused],
          moved: [
            { field: "lead_time_days", agent_value: "3", current_value: "9" },
          ],
        },
      ],
    });
    renderWithProviders(
      <UndoToastProvider>
        <AgentChangesPage />
      </UndoToastProvider>,
    );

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

  it("shows a party the agent added with no Undo", async () => {
    serveHome({
      agent: [
        {
          id: "70000000-0000-0000-0000-000000000020",
          made: true,
          undoable: false,
          words: "Added with Kind: Firm",
          author: "checker",
          changes: [
            makeChange({
              ...agentChange,
              id: "70000000-0000-0000-0000-000000000020",
              record_kind: "party",
              field: "name",
              old_value: null,
              new_value: "Oak Fence Co",
              why: "Named in the quote",
              source: "quote",
            }),
          ],
          moved: [],
        },
      ],
    });
    renderWithProviders(
      <UndoToastProvider>
        <AgentChangesPage />
      </UndoToastProvider>,
    );

    const agent = await card("Agent changes on your items");
    const row = (await within(agent).findByText("Named in the quote")).closest(
      "li",
    ) as HTMLElement;
    expect(row).toHaveTextContent("Added; a record is never removed.");
    expect(within(row).queryByRole("button", { name: "Undo" })).toBeNull();
  });

  it("says when nothing waits", async () => {
    serveHome();
    renderWithProviders(
      <UndoToastProvider>
        <AgentChangesPage />
      </UndoToastProvider>,
    );
    expect(
      await screen.findByText("No agent has changed your items."),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Nothing is proposed for you."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Held for you" })).toBeNull();
    expect(screen.queryByRole("region", { name: "Yes to all" })).toBeNull();
  });

  it("says it is loading, not that no agent changed anything, until the list arrives", async () => {
    serveHome();
    server.use(
      http.get("/api/v1/home/agent-changes", () => new Promise(() => {})),
    );
    renderWithProviders(
      <UndoToastProvider>
        <AgentChangesPage />
      </UndoToastProvider>,
    );

    const agent = await card("Agent changes on your items");
    expect(agent).toHaveTextContent("Loading agent changes...");
    expect(agent).not.toHaveTextContent("No agent has changed your items.");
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
    serveHome({
      firstView: makeFirstView({ needs_you: [makeLine(), proposal] }),
    });
    const sent: unknown[] = [];
    server.use(
      http.patch("/api/v1/home/items/:id", async ({ request }) => {
        sent.push(await request.json());
        return HttpResponse.json(proposal.id);
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(
      <UndoToastProvider>
        <AgentChangesPage />
      </UndoToastProvider>,
    );

    const proposed = await card("Proposed for you");
    await waitFor(() =>
      expect(proposed).toHaveTextContent("Clean the gutters"),
    );
    expect(proposed).not.toHaveTextContent("Pour the pad");
    await user.click(
      within(proposed).getByRole("button", { name: "No: Clean the gutters" }),
    );
    const notice = await screen.findByRole("status");
    await waitFor(() =>
      expect(notice).toHaveTextContent("Said no to Clean the gutters."),
    );
    await user.click(screen.getByRole("button", { name: "Undo" }));
    await waitFor(() =>
      expect(sent).toEqual([
        {
          changes: { status: "dropped" },
          expect: { status: "proposed" },
          why: "Said no on the Home page",
        },
        {
          changes: { status: "proposed" },
          expect: { status: "dropped" },
          why: "Undid an answer on the Home page",
        },
      ]),
    );
  });
});
