import { HttpResponse, http } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import type { CreatePriorityListRequest } from "@/api/generated/model";
import { useIdentityStore } from "@/lib/identity";
import { server } from "@/test/server";
import {
  renderWithProviders,
  screen,
  userEvent,
  waitFor,
  within,
} from "@/test/test-utils";
import { ALICE_ID, IDS, makeFirstView, serveWork } from "@/test/work-fixtures";
import { WorkPage } from "./WorkPage";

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
    expect(region("Yours to do")).toHaveTextContent("And 2 more");
    expect(region("Firm dues")).toHaveTextContent("No firm dues.");
    expect(
      within(region("Decisions due")).getByRole("link", { name: "Shed roof" }),
    ).toHaveAttribute("href", `/work/decisions/${IDS.roof}`);
    expect(screen.getByRole("link", { name: "Areas" })).toHaveAttribute(
      "href",
      "/work/areas",
    );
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
        priority_list_id: null,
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
    await user.click(screen.getByRole("button", { name: "Build the shed" }));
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
});
