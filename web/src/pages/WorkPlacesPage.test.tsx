import { Route, Routes } from "react-router";
import { describe, expect, it } from "vitest";
import { renderWithProviders, screen, within } from "@/test/test-utils";
import { serveWork } from "@/test/work-fixtures";
import { makeVisualTracker } from "@/test/work-visual-fixtures";
import { WorkPlacesPage } from "./WorkPlacesPage";

describe("WorkPlacesPage", () => {
  it("shows each place's open items by state, and an empty place as clear", async () => {
    serveWork({ tracker: makeVisualTracker() });
    renderWithProviders(
      <Routes>
        <Route path="/work/places" element={<WorkPlacesPage />} />
      </Routes>,
      { routerProps: { initialEntries: ["/work/places"] } },
    );
    const yard = await screen.findByRole("region", { name: "Back yard" });
    expect(
      within(yard).getByRole("listitem", { name: "Blocked: 1" }),
    ).toHaveTextContent("Pour the pad");
    expect(
      within(yard).getByRole("listitem", { name: "Waiting: 1" }),
    ).toHaveTextContent("Fence quote");
    expect(yard).toHaveTextContent("2 open");

    const bench = screen.getByRole("region", { name: "Potting bench" });
    expect(bench).toHaveTextContent("Part of Back yard");
    expect(
      within(bench).getByRole("listitem", { name: "Ready: 1" }),
    ).toHaveTextContent("Paint the shed");

    const garage = screen.getByRole("region", { name: "Garage" });
    expect(garage).toHaveTextContent("Clear");
    expect(within(garage).queryByRole("listitem")).toBeNull();
    expect(
      screen.getByRole("link", { name: "Add or change places" }),
    ).toHaveAttribute("href", "/work/records");
  });
});
