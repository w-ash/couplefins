import { HttpResponse, http } from "msw";
import { describe, expect, it } from "vitest";
import { countsRead } from "@/test/home/builders";
import { server } from "@/test/server";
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

  it("shows the Home tier's first four pages on a Home page, and the rest under More", async () => {
    renderWithProviders(<BottomNav />, {
      routerProps: { initialEntries: ["/home/tasks"] },
    });
    expect(tabs()).toEqual(["Projects", "Needs you", "Tasks", "Decisions"]);
    expect(screen.getByRole("link", { name: "Tasks" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(screen.getByRole("link", { name: "Projects" })).not.toHaveAttribute(
      "aria-current",
    );
    expect(await moreLinks()).toEqual([
      "People and firms",
      "Places",
      "Captures",
      "Agent changes",
      "Settings",
    ]);
  });

  it.each([["/insights"], ["/upload"], ["/settings"]])(
    "marks More as current on %s, which lives behind it",
    (path) => {
      renderWithProviders(<BottomNav />, {
        routerProps: { initialEntries: [path] },
      });
      // More opens a sheet, so it is marked current, not "page".
      expect(screen.getByRole("button", { name: "More" })).toHaveAttribute(
        "aria-current",
        "true",
      );
      const nav = screen.getByRole("navigation", { name: "Mobile navigation" });
      expect(
        within(nav)
          .getAllByRole("link")
          .filter((link) => link.hasAttribute("aria-current")),
      ).toEqual([]);
    },
  );

  it("leaves More unmarked on a page with a tab", () => {
    renderWithProviders(<BottomNav />, {
      routerProps: { initialEntries: ["/home/tasks"] },
    });
    expect(screen.getByRole("button", { name: "More" })).not.toHaveAttribute(
      "aria-current",
    );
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

  it("puts the Needs you figure on its tab alone, named with it, once the counts load", async () => {
    server.use(
      http.get("/api/v1/home/counts", () => HttpResponse.json(countsRead(4))),
    );
    renderWithProviders(<BottomNav />, {
      routerProps: { initialEntries: ["/home/tasks"] },
    });
    const tab = await screen.findByRole("link", { name: "Needs you, 4" });
    expect(tab.querySelector("[data-count]")).toHaveAttribute(
      "data-count",
      "4",
    );
    const nav = screen.getByRole("navigation", { name: "Mobile navigation" });
    expect(nav.querySelectorAll("[data-count]")).toHaveLength(1);
  });
});
