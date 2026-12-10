import { Route, Routes } from "react-router";
import { describe, expect, it } from "vitest";
import { renderWithProviders, screen, within } from "@/test/test-utils";
import { serveWork } from "@/test/work-fixtures";
import { makeVisualTracker } from "@/test/work-visual-fixtures";
import { WorkTimelinePage } from "./WorkTimelinePage";

function renderTimeline() {
  serveWork({ tracker: makeVisualTracker() });
  return renderWithProviders(
    <Routes>
      <Route path="/work/timeline" element={<WorkTimelinePage />} />
    </Routes>,
    { routerProps: { initialEntries: ["/work/timeline"] } },
  );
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
});
