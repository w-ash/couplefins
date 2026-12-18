import { describe, expect, it } from "vitest";
import { serveHome } from "@/test/home-fixtures";
import { makeVisualHome } from "@/test/home-visual-fixtures";
import { renderRoute, screen, within } from "@/test/test-utils";
import { PlacesPage } from "./PlacesPage";

describe("PlacesPage", () => {
  it("is a menu page, with no link back to Home", async () => {
    serveHome({ home: makeVisualHome() });
    renderRoute(<PlacesPage />, { path: "/home/places" });
    await screen.findByRole("region", { name: "Back yard" });
    expect(screen.queryByRole("link", { name: "Home" })).toBeNull();
  });

  it("shows each place's open items by state, and an empty place as clear", async () => {
    serveHome({ home: makeVisualHome() });
    renderRoute(<PlacesPage />, { path: "/home/places" });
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
    ).toHaveAttribute("href", "/home/records");
  });
});
