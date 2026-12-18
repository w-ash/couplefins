import { describe, expect, it } from "vitest";
import {
  renderWithProviders,
  screen,
  userEvent,
  within,
} from "@/test/test-utils";
import { BottomNav } from "./BottomNav";

function tabs() {
  const nav = screen.getByRole("navigation", { name: "Mobile navigation" });
  return within(nav)
    .getAllByRole("link")
    .map((link) => link.textContent);
}

/** The links in the More sheet, in order, leaving out Ask. */
async function moreLinks() {
  await userEvent.click(screen.getByRole("button", { name: "More" }));
  const sheet = screen.getByRole("dialog", { hidden: true });
  return within(sheet)
    .getAllByRole("link", { hidden: true })
    .map((link) => link.textContent)
    .filter((label) => label !== "Ask");
}

describe("BottomNav", () => {
  it("shows the Money tier's first four pages, the Dashboard by its name", () => {
    renderWithProviders(<BottomNav />, {
      routerProps: { initialEntries: ["/budget"] },
    });
    expect(tabs()).toEqual(["Dashboard", "Txns", "Settle", "Budget"]);
    expect(screen.getByRole("link", { name: "Budget" })).toHaveAttribute(
      "aria-current",
      "page",
    );
  });

  it("puts the rest of Money and Settings under More", async () => {
    renderWithProviders(<BottomNav />, {
      routerProps: { initialEntries: ["/"] },
    });
    expect(await moreLinks()).toEqual([
      "Insights",
      "Ownership",
      "Upload",
      "Settings",
    ]);
  });

  it("shows the Home tier's pages on a Home page, with only Settings under More", async () => {
    renderWithProviders(<BottomNav />, {
      routerProps: { initialEntries: ["/work/review"] },
    });
    expect(tabs()).toEqual(["Overview", "Changes", "People", "Places"]);
    expect(screen.getByRole("link", { name: "Changes" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(screen.getByRole("link", { name: "Overview" })).not.toHaveAttribute(
      "aria-current",
    );
    expect(await moreLinks()).toEqual(["Settings"]);
  });

  it("marks the current page in the More sheet as the tabs do", async () => {
    renderWithProviders(<BottomNav />, {
      routerProps: { initialEntries: ["/ownership"] },
    });
    await userEvent.click(screen.getByRole("button", { name: "More" }));
    const sheet = screen.getByRole("dialog", { hidden: true });
    expect(
      within(sheet)
        .getAllByRole("link", { hidden: true })
        .filter((link) => link.getAttribute("aria-current") === "page")
        .map((link) => link.textContent),
    ).toEqual(["Ownership"]);
  });
});
