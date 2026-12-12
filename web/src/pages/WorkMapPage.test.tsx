import { describe, expect, it } from "vitest";
import { renderRoute, screen, userEvent, within } from "@/test/test-utils";
import { serveWork } from "@/test/work-fixtures";
import {
  makeVisualFirstView,
  makeVisualTracker,
  V,
} from "@/test/work-visual-fixtures";
import { WorkMapPage } from "./WorkMapPage";

function renderMap(url = "/work/map") {
  serveWork({
    tracker: makeVisualTracker(),
    firstView: makeVisualFirstView(),
  });
  return renderRoute(<WorkMapPage />, { path: "/work/map", url });
}

function drawnEdge(map: Element, from: string, to: string) {
  return map.querySelector(`[data-edge][data-from="${from}"][data-to="${to}"]`);
}

function wordsRow(title: string) {
  return within(screen.getByRole("list", { name: "Links in words" }))
    .getAllByRole("listitem")
    .find((li) =>
      li.querySelector("a")?.textContent?.startsWith(title),
    ) as HTMLElement;
}

describe("WorkMapPage", () => {
  it("opens on the first project in the first view's order", async () => {
    renderMap("/work/map?as=words");
    await screen.findByRole("list", { name: "Links in words" });
    expect(screen.getByLabelText("Show")).toHaveValue(V.fence);
    expect(wordsRow("Fix the fence")).toHaveTextContent(
      "Holds up: Pour the pad (Build the shed)",
    );
    expect(wordsRow("Fence quote")).toBeDefined();
    expect(screen.queryByText("Paint the shed")).toBeNull();
  });

  it("words each open item's waits, and names a broken link", async () => {
    renderMap(`/work/map?as=words&project=${V.shed}`);
    await screen.findByRole("list", { name: "Links in words" });
    expect(wordsRow("Pour the pad")).toHaveTextContent(
      "After: Fix the fence (Project)",
    );
    expect(wordsRow("Paint the shed")).toHaveTextContent(
      "After: Order the old paint (Dropped · broken link)",
    );
    expect(wordsRow("Hang the door")).toHaveTextContent(
      "After: Pick a door (Merged · broken link)",
    );
    expect(wordsRow("Build the beds")).toHaveTextContent(
      "Task · Part of Raised beds",
    );
    // Closed items are named in the links, never rows of their own.
    expect(wordsRow("Order the old paint")).toBeUndefined();
  });

  it("draws a task waiting on another project's finish, with each link", async () => {
    renderMap(`/work/map?project=all`);
    const map = await screen.findByRole("figure", { name: "Dependency map" });
    const wait = drawnEdge(map, V.fence, V.pad);
    expect(wait).toHaveAttribute("data-kind", "blocker");
    expect(wait).toHaveAttribute("data-broken", "false");
    expect(drawnEdge(map, V.shed, V.pad)).toHaveAttribute(
      "data-kind",
      "parent",
    );
    expect(drawnEdge(map, V.fence, V.quote)).toHaveAttribute(
      "data-kind",
      "parent",
    );
    for (const title of ["Build the shed", "Fix the fence", "Pour the pad"]) {
      expect(
        within(map).getByRole("link", { name: new RegExp(`: ${title},`) }),
      ).toBeInTheDocument();
    }
  });

  it("draws a link to a Dropped or Merged item in red", async () => {
    renderMap(`/work/map?project=all`);
    const map = await screen.findByRole("figure", { name: "Dependency map" });
    for (const [from, to] of [
      [V.oldPaint, V.paint],
      [V.oldDoor, V.door],
    ]) {
      const broken = drawnEdge(map, from, to);
      expect(broken).toHaveAttribute("data-broken", "true");
      expect(broken?.querySelector("path")).toHaveClass("stroke-destructive");
    }
    expect(
      drawnEdge(map, V.fence, V.pad)?.querySelector("path"),
    ).not.toHaveClass("stroke-destructive");
  });

  it("switches between words and the drawing, and narrows to one project", async () => {
    renderMap(`/work/map?project=all`);
    await screen.findByRole("figure", { name: "Dependency map" });
    await userEvent.selectOptions(
      screen.getByLabelText("Show"),
      "Fix the fence",
    );
    const map = screen.getByRole("figure", { name: "Dependency map" });
    expect(drawnEdge(map, V.fence, V.pad)).not.toBeNull();
    expect(drawnEdge(map, V.oldPaint, V.paint)).toBeNull();
    await userEvent.click(screen.getByRole("radio", { name: "In words" }));
    expect(screen.queryByRole("figure", { name: "Dependency map" })).toBeNull();
    expect(wordsRow("Fence quote")).toBeDefined();
  });
});
