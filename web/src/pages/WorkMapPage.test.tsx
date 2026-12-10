import { Route, Routes } from "react-router";
import { describe, expect, it } from "vitest";
import {
  renderWithProviders,
  screen,
  userEvent,
  within,
} from "@/test/test-utils";
import { serveWork } from "@/test/work-fixtures";
import { makeVisualTracker, V } from "@/test/work-visual-fixtures";
import { WorkMapPage } from "./WorkMapPage";

function renderMap() {
  serveWork({ tracker: makeVisualTracker() });
  return renderWithProviders(
    <Routes>
      <Route path="/work/map" element={<WorkMapPage />} />
    </Routes>,
    { routerProps: { initialEntries: ["/work/map"] } },
  );
}

function drawnEdge(map: Element, from: string, to: string) {
  return map.querySelector(`[data-edge][data-from="${from}"][data-to="${to}"]`);
}

describe("WorkMapPage", () => {
  it("draws a task waiting on another project's finish, with each link", async () => {
    renderMap();
    const map = await screen.findByRole("img", { name: "Dependency map" });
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
        within(map).getByRole("link", { name: new RegExp(`^${title},`) }),
      ).toBeInTheDocument();
    }
    const links = screen.getByRole("list", { name: "Links", hidden: true });
    expect(links).toHaveTextContent("Pour the pad waits on Fix the fence");
  });

  it("draws a link to a Dropped or Merged item in red", async () => {
    renderMap();
    const map = await screen.findByRole("img", { name: "Dependency map" });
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
    const links = screen.getByRole("list", { name: "Links", hidden: true });
    expect(links).toHaveTextContent(
      "Paint the shed waits on Order the old paint. Broken: Order the old paint is Dropped",
    );
    expect(links).toHaveTextContent(
      "Hang the door waits on Pick a door. Broken: Pick a door is Merged",
    );
  });

  it("narrows to one project and what its work holds up", async () => {
    renderMap();
    await screen.findByRole("img", { name: "Dependency map" });
    await userEvent.selectOptions(
      screen.getByLabelText("Show"),
      "Fix the fence",
    );
    const map = screen.getByRole("img", { name: "Dependency map" });
    expect(drawnEdge(map, V.fence, V.pad)).not.toBeNull();
    expect(drawnEdge(map, V.oldPaint, V.paint)).toBeNull();
  });
});
