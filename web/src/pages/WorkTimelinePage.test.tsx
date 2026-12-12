import { describe, expect, it } from "vitest";
import { server } from "@/test/server";
import { renderRoute, screen, userEvent, within } from "@/test/test-utils";
import { serveWork, trackerDown } from "@/test/work-fixtures";
import { makeVisualTracker } from "@/test/work-visual-fixtures";
import { WorkTimelinePage } from "./WorkTimelinePage";

function renderTimeline() {
  serveWork({ tracker: makeVisualTracker() });
  return renderRoute(<WorkTimelinePage />, { path: "/work/timeline" });
}

function row(list: HTMLElement, title: string) {
  return within(list)
    .getAllByRole("listitem")
    .find((li) => li.textContent?.includes(title)) as HTMLElement;
}

describe("WorkTimelinePage", () => {
  it("shows a moved date against its baseline", async () => {
    renderTimeline();
    const list = await screen.findByRole("list", { name: "Dated work" });
    const pad = row(list, "Pour the pad");
    expect(pad).toHaveTextContent(
      "Finish moved from Dec 16 to Dec 20, 4 days later",
    );
    expect(pad.querySelector('[data-mark="baseline"]')).not.toBeNull();
    expect(pad.querySelector('[data-mark="bar"]')).not.toBeNull();
    // A date that never moved has no baseline mark.
    expect(
      row(list, "Frame done").querySelector('[data-mark="baseline"]'),
    ).toBeNull();
  });

  it("shows each milestone in the six weeks, and counts undated work", async () => {
    renderTimeline();
    const list = await screen.findByRole("list", { name: "Dated work" });
    for (const [title, when] of [
      ["Frame done", "Milestone · Dec 22"],
      ["Inspection", "Milestone · Jan 5"],
    ]) {
      const milestone = row(list, title);
      expect(milestone).toHaveAttribute("data-milestone", "true");
      expect(milestone).toHaveTextContent(when);
      expect(milestone.querySelector('[data-mark="milestone"]')).not.toBeNull();
    }
    expect(list).not.toHaveTextContent("Final walk-through");
    expect(
      screen.getByText("5 open tasks with no dates, not drawn."),
    ).toBeInTheDocument();
    expect(
      screen.getByText("1 open item dated outside these six weeks."),
    ).toBeInTheDocument();
    expect(screen.getByText("Dec 7")).toBeInTheDocument();
  });

  it("lists projects first, points a bar the window cuts, and counts on top", async () => {
    renderTimeline();
    const list = await screen.findByRole("list", { name: "Dated work" });
    const rows = within(list).getAllByRole("listitem");
    expect(rows[0]).toHaveTextContent("Fix the fence");
    expect(rows[0]).toHaveTextContent("Project · Start Nov 20 · Finish Feb 1");
    const bar = rows[0].querySelector('[data-mark="bar"]');
    expect(bar).toHaveAttribute("data-clipped", "both");
    expect(bar).toHaveTextContent(
      "Runs from before and on after these six weeks",
    );
    expect(
      row(list, "Pour the pad").querySelector('[data-mark="bar"]'),
    ).not.toHaveAttribute("data-clipped");
    const count = screen.getByText("5 open tasks with no dates, not drawn.");
    expect(
      count.compareDocumentPosition(list) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
  });

  it("shows the load error, then the timeline after Try Again", async () => {
    serveWork();
    server.use(trackerDown());
    renderRoute(<WorkTimelinePage />, { path: "/work/timeline" });
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "An unexpected error occurred",
    );
    expect(screen.queryByRole("list", { name: "Dated work" })).toBeNull();
    serveWork({ tracker: makeVisualTracker() });
    await userEvent
      .setup()
      .click(screen.getByRole("button", { name: "Try Again" }));
    expect(
      await screen.findByRole("list", { name: "Dated work" }),
    ).toBeInTheDocument();
  });
});
