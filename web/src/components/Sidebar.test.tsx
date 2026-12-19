import { HttpResponse, http } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { useIdentityStore } from "@/lib/identity";
import { countsRead } from "@/test/home/builders";
import { server } from "@/test/server";
import {
  renderWithProviders,
  screen,
  userEvent,
  waitFor,
  within,
} from "@/test/test-utils";
import { Sidebar } from "./Sidebar";

function renderAt(path: string) {
  return renderWithProviders(<Sidebar />, {
    routerProps: { initialEntries: [path] },
  });
}

/** The menu's links as [label, href], in order. */
function menuLinks() {
  const nav = screen.getByRole("navigation", { name: "App navigation" });
  return within(nav)
    .getAllByRole("link")
    .map((link) => [link.textContent, link.getAttribute("href")]);
}

describe("Sidebar", () => {
  beforeEach(() => {
    useIdentityStore.setState({
      currentPersonId: "p1",
      currentPersonName: "Alice",
    });
    server.use(
      http.post(
        "/api/v1/auth/logout",
        () => new HttpResponse(null, { status: 204 }),
      ),
    );
  });

  it("renders the wordmark", async () => {
    renderAt("/upload");
    expect(screen.getByText("CoupleFins")).toBeInTheDocument();
  });

  it("lists the Money tier on a Money page, with Settings at the foot", () => {
    renderAt("/upload");
    expect(menuLinks()).toEqual([
      ["Dashboard", "/"],
      ["Transactions", "/transactions"],
      ["Settle Up", "/settle"],
      ["Budget", "/budget"],
      ["Insights", "/insights"],
      ["Ownership", "/ownership"],
      ["Upload", "/upload"],
      ["Settings", "/settings"],
    ]);
  });

  it("lists the Home tier on a Home page", () => {
    renderAt("/home/places");
    expect(menuLinks()).toEqual([
      ["Projects", "/home/projects"],
      ["Needs you", "/home/needs-you"],
      ["Tasks", "/home/tasks"],
      ["Decisions", "/home/decisions"],
      ["People and firms", "/home/people"],
      ["Places", "/home/places"],
      ["Captures", "/home/captures"],
      ["Agent changes", "/home/review"],
      ["Settings", "/settings"],
    ]);
  });

  it("keeps the tier the reader was in on Settings, which is in neither", async () => {
    renderAt("/home/review");
    await userEvent.click(screen.getByRole("link", { name: "Settings" }));
    expect(menuLinks().map(([label]) => label)).toEqual([
      "Projects",
      "Needs you",
      "Tasks",
      "Decisions",
      "People and firms",
      "Places",
      "Captures",
      "Agent changes",
      "Settings",
    ]);
    const tiers = screen.getByRole("navigation", { name: "Tiers" });
    expect(within(tiers).getByRole("link", { name: "Home" })).toHaveAttribute(
      "aria-current",
      "true",
    );
  });

  it("shows Money on Settings when no tier was opened before", () => {
    renderAt("/settings");
    expect(menuLinks()[0]).toEqual(["Dashboard", "/"]);
  });

  it("opens each tier on its first page and marks the current tier", () => {
    renderAt("/home/projects/p1");
    const tiers = screen.getByRole("navigation", { name: "Tiers" });
    const money = within(tiers).getByRole("link", { name: "Money" });
    const home = within(tiers).getByRole("link", { name: "Home" });
    expect(money).toHaveAttribute("href", "/");
    expect(money).not.toHaveAttribute("aria-current");
    expect(home).toHaveAttribute("href", "/home/projects");
    expect(home).toHaveAttribute("aria-current", "true");
  });

  it.each([
    ["/home/review", "Agent changes"],
    ["/home/projects/p1", "Projects"],
    ["/home/phases/ph1", "Projects"],
    ["/settle", "Settle Up"],
    ["/", "Dashboard"],
    ["/settings", "Settings"],
  ])("on %s marks %s, and only it", (path, label) => {
    renderAt(path);
    const nav = screen.getByRole("navigation", { name: "App navigation" });
    const current = within(nav)
      .getAllByRole("link")
      .filter((link) => link.getAttribute("aria-current") === "page");
    expect(current.map((link) => link.textContent)).toEqual([label]);
  });

  it("the menu has eight entries and one figure", async () => {
    server.use(
      http.get("/api/v1/home/counts", () => HttpResponse.json(countsRead(7))),
    );
    renderAt("/home/tasks");
    await screen.findByText("7");
    const nav = screen.getByRole("navigation", { name: "App navigation" });
    const figures = within(nav)
      .getAllByRole("link")
      .filter((link) => /\d/.test(link.textContent ?? ""));
    expect(figures.map((link) => link.textContent)).toEqual(["Needs you, 7"]);
    expect(within(nav).getAllByRole("link")).toHaveLength(9);
  });

  it("shows no figure at zero", async () => {
    server.use(
      http.get("/api/v1/home/counts", () => HttpResponse.json(countsRead(0))),
    );
    renderAt("/home/tasks");
    await waitFor(() =>
      expect(screen.getByRole("link", { name: "Needs you" })).toBeVisible(),
    );
    expect(screen.queryByText("0")).toBeNull();
  });

  it("folds to a rail of icons beside an open record panel under 1600 px", () => {
    renderWithProviders(<Sidebar />, {
      routerProps: {
        initialEntries: [
          {
            pathname: "/home/tasks/t1",
            state: { background: { pathname: "/home/tasks" }, depth: 0 },
          },
        ],
      },
    });
    const aside = screen.getByRole("complementary", {
      name: "Main navigation",
    });
    expect(aside).toHaveClass("w-15");
    expect(screen.queryByText("CoupleFins")).toBeNull();
    expect(screen.queryByRole("navigation", { name: "Tiers" })).toBeNull();
    // Each entry is its icon, named by its tooltip; Tasks is still the current page.
    expect(screen.getByRole("link", { name: "Tasks" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(screen.getByRole("link", { name: "Alice" })).toHaveAttribute(
      "href",
      "/settings",
    );
  });

  it("displays the current person name", () => {
    renderAt("/upload");
    expect(screen.getByText("Alice")).toBeInTheDocument();
  });

  it("has a logout button", () => {
    renderAt("/upload");
    expect(screen.getByRole("button", { name: "Log out" })).toBeInTheDocument();
  });

  it("clears identity on logout", async () => {
    const user = userEvent.setup();
    renderAt("/upload");

    await user.click(screen.getByRole("button", { name: "Log out" }));

    await waitFor(() => {
      expect(useIdentityStore.getState().currentPersonId).toBeNull();
      expect(useIdentityStore.getState().currentPersonName).toBeNull();
    });
  });

  it("has aria-label on aside and nav", () => {
    renderAt("/upload");
    expect(
      screen.getByRole("complementary", { name: "Main navigation" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("navigation", { name: "App navigation" }),
    ).toBeInTheDocument();
  });
});
