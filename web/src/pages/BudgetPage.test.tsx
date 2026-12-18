import { fireEvent } from "@testing-library/react";
import { HttpResponse, http } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import type {
  BudgetOverviewResponse,
  GroupBudgetStatusResponse,
} from "@/api/generated/model";
import { server } from "@/test/server";
import {
  renderWithProviders,
  screen,
  waitFor,
  within,
} from "@/test/test-utils";
import { BudgetPage } from "./BudgetPage";

function makeGroupStatus(
  overrides: Partial<GroupBudgetStatusResponse> = {},
): GroupBudgetStatusResponse {
  return {
    group_id: "g1",
    group_name: "Food & Dining",
    budget_id: null,
    monthly_budget: null,
    monthly_spent: 0,
    ytd_budget: null,
    ytd_spent: 0,
    monthly_health: null,
    ytd_health: null,
    average_monthly_spending: 0,
    budgeted_months: 0,
    categories: [],
    ...overrides,
  };
}

function makeCategory(category: string, total_amount: number) {
  return {
    category,
    total_amount,
    transaction_count: 1,
    include_personal: false,
    household_amount: 0,
    personal_amounts: [],
  };
}

// The backend always returns a status for every seeded category group,
// budgeted or not — group_statuses is never actually empty. The gate for
// "no budgets set yet" is data.budgets.length === 0.
const emptyOverview: BudgetOverviewResponse = {
  year: 2026,
  month: 3,
  group_statuses: [
    makeGroupStatus(),
    makeGroupStatus({ group_id: "g2", group_name: "Auto & Transport" }),
  ],
  total_monthly_budget: 0,
  total_monthly_spent: 0,
  total_ytd_budget: 0,
  total_ytd_spent: 0,
  budgets: [],
};

const emptyOverviewWithCopySource: BudgetOverviewResponse = {
  ...emptyOverview,
  copyable_source: { year: 2026, month: 2 },
};

const overviewWithData: BudgetOverviewResponse = {
  year: 2026,
  month: 3,
  group_statuses: [
    makeGroupStatus({
      budget_id: "b1",
      monthly_budget: 500,
      monthly_spent: 350,
      ytd_budget: 1500,
      ytd_spent: 1100,
      monthly_health: "on_track",
      ytd_health: "near_limit",
      average_monthly_spending: 366.67,
      budgeted_months: 3,
      categories: [
        makeCategory("Groceries", 200),
        makeCategory("Dining Out", 150),
      ],
    }),
    makeGroupStatus({
      group_id: "g2",
      group_name: "Auto & Transport",
      monthly_spent: 75,
      ytd_spent: 200,
      average_monthly_spending: 66.67,
      categories: [makeCategory("Gas", 75)],
    }),
  ],
  total_monthly_budget: 500,
  total_monthly_spent: 350,
  total_ytd_budget: 1500,
  total_ytd_spent: 1100,
  budgets: [
    { id: "b1", group_id: "g1", monthly_amount: 500, year: 2026, month: 1 },
  ],
};

const overviewWithUncategorized: BudgetOverviewResponse = {
  ...overviewWithData,
  group_statuses: [
    ...overviewWithData.group_statuses,
    makeGroupStatus({
      group_id: null,
      group_name: "Uncategorized",
      monthly_spent: 40,
      ytd_spent: 40,
      categories: [
        { ...makeCategory("Totally New Category", 40), household_amount: 40 },
      ],
    }),
  ],
};

// Fast Food only had spend in an earlier month — present in ytd_categories,
// absent from the (current-month) categories list.
const overviewWithYtdOnlyCategory: BudgetOverviewResponse = {
  ...overviewWithData,
  group_statuses: overviewWithData.group_statuses.map((s) =>
    s.group_id === "g1"
      ? {
          ...s,
          ytd_categories: [...s.categories, makeCategory("Fast Food", 90)],
        }
      : s,
  ),
};

describe("BudgetPage", () => {
  beforeEach(() => {
    server.use(
      http.get("/api/v1/budgets/overview", () =>
        HttpResponse.json(emptyOverview),
      ),
      http.get("/api/v1/category-groups", () => HttpResponse.json([])),
      http.get("/api/v1/category-mappings/unmapped", () =>
        HttpResponse.json([]),
      ),
    );
  });

  it("holds the category groups, empty until an upload brings categories", async () => {
    renderWithProviders(<BudgetPage />);
    const groups = await screen.findByRole("region", {
      name: "Category Groups",
    });
    expect(groups.querySelector("h2")).toHaveAttribute("id", "category-groups");
    expect(
      await within(groups).findByText(/No categories yet/),
    ).toBeInTheDocument();
    expect(within(groups).getByText("Upload a CSV")).toBeInTheDocument();
  });

  it("renders the budget heading", () => {
    renderWithProviders(<BudgetPage />);
    expect(screen.getByRole("heading", { name: "Budget" })).toBeInTheDocument();
  });

  it("takes the month from the response when the URL names none", async () => {
    let requested: URLSearchParams | undefined;
    server.use(
      http.get("/api/v1/budgets/overview", ({ request }) => {
        requested = new URL(request.url).searchParams;
        return HttpResponse.json(emptyOverview);
      }),
    );

    renderWithProviders(<BudgetPage />);

    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: "March 2026" }),
      ).toBeInTheDocument();
    });
    // The period must be omitted, never sent as "null".
    expect(requested?.has("year")).toBe(false);
    expect(requested?.has("month")).toBe(false);
  });

  it("sends the URL's month when it names one", async () => {
    let requested: URLSearchParams | undefined;
    server.use(
      http.get("/api/v1/budgets/overview", ({ request }) => {
        requested = new URL(request.url).searchParams;
        return HttpResponse.json(emptyOverview);
      }),
    );

    renderWithProviders(<BudgetPage />, {
      routerProps: { initialEntries: ["/?year=2025&month=7"] },
    });

    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: "July 2025" }),
      ).toBeInTheDocument();
    });
    expect(requested?.get("year")).toBe("2025");
    expect(requested?.get("month")).toBe("7");
  });

  it("leaves the month picker inert until the month is known", async () => {
    renderWithProviders(<BudgetPage />);

    expect(
      screen.getByRole("button", { name: "Loading month" }),
    ).toBeDisabled();
    expect(
      await screen.findByRole("button", { name: "March 2026" }),
    ).toBeEnabled();
  });

  it("shows empty state when no budgets exist", async () => {
    renderWithProviders(<BudgetPage />);

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: "Add your first budget" }),
      ).toBeInTheDocument();
    });
  });

  it("shows the copy-budgets card when a previous month has budgets", async () => {
    server.use(
      http.get("/api/v1/budgets/overview", () =>
        HttpResponse.json(emptyOverviewWithCopySource),
      ),
    );

    renderWithProviders(<BudgetPage />);

    await waitFor(() => {
      expect(
        screen.getByRole("heading", {
          name: "Copy budgets from February 2026",
        }),
      ).toBeInTheDocument();
    });

    expect(
      screen.queryByRole("heading", { name: "Add your first budget" }),
    ).not.toBeInTheDocument();
  });

  it("renders budgeted groups with health indicator", async () => {
    server.use(
      http.get("/api/v1/budgets/overview", () =>
        HttpResponse.json(overviewWithData),
      ),
    );

    renderWithProviders(<BudgetPage />);

    expect(await screen.findByText("Food & Dining")).toBeInTheDocument();
    expect(screen.getByText("On track")).toBeInTheDocument();
  });

  it("renders unbudgeted groups section", async () => {
    server.use(
      http.get("/api/v1/budgets/overview", () =>
        HttpResponse.json(overviewWithData),
      ),
    );

    renderWithProviders(<BudgetPage />);

    expect(await screen.findByText("Auto & Transport")).toBeInTheDocument();

    expect(screen.getByText("Spending without a budget")).toBeInTheDocument();
  });

  it("renders the Uncategorized row (group_id: null) without crashing", async () => {
    server.use(
      http.get("/api/v1/budgets/overview", () =>
        HttpResponse.json(overviewWithUncategorized),
      ),
    );

    renderWithProviders(<BudgetPage />);

    expect(await screen.findByText("Uncategorized")).toBeInTheDocument();

    // It has no budget, so it lands in the unbudgeted section with everything else.
    expect(screen.getByText("Spending without a budget")).toBeInTheDocument();
  });

  it("renders summary stats", async () => {
    server.use(
      http.get("/api/v1/budgets/overview", () =>
        HttpResponse.json(overviewWithData),
      ),
    );

    renderWithProviders(<BudgetPage />);

    await waitFor(() => {
      expect(screen.getByText("Total budget")).toBeInTheDocument();
    });

    expect(screen.getByText("Total spent")).toBeInTheDocument();
    expect(screen.getByText("Remaining")).toBeInTheDocument();
  });

  it("has monthly/ytd toggle", () => {
    renderWithProviders(<BudgetPage />);

    expect(screen.getByText("Monthly")).toBeInTheDocument();
    expect(screen.getByText("Year to date")).toBeInTheDocument();
  });

  it("offers sorting only once two groups are budgeted", async () => {
    server.use(
      http.get("/api/v1/budgets/overview", () =>
        HttpResponse.json(overviewWithData),
      ),
    );
    const { unmount } = renderWithProviders(<BudgetPage />);
    expect(await screen.findByText("Food & Dining")).toBeInTheDocument();
    expect(screen.queryByText("Urgency")).not.toBeInTheDocument();
    unmount();

    server.use(
      http.get("/api/v1/budgets/overview", () =>
        HttpResponse.json({
          ...overviewWithData,
          group_statuses: overviewWithData.group_statuses.map((s) => ({
            ...s,
            monthly_budget: 100,
          })),
        }),
      ),
    );
    renderWithProviders(<BudgetPage />);
    expect(
      await screen.findByRole("radio", { name: "Urgency" }),
    ).toBeInTheDocument();
    // The Category Groups form below has its own "Spending" kind.
    const groups = screen.getByRole("region", { name: "Category Groups" });
    expect(
      screen
        .getAllByRole("radio", { name: "Spending" })
        .filter((radio) => !groups.contains(radio)),
    ).toHaveLength(1);
    expect(screen.getByRole("radio", { name: "Name" })).toBeInTheDocument();
  });

  it("labels the true share spent and leaves out groups with no spending", async () => {
    server.use(
      http.get("/api/v1/budgets/overview", () =>
        HttpResponse.json({
          ...overviewWithData,
          group_statuses: [
            { ...overviewWithData.group_statuses[0], monthly_spent: 825 },
            ...overviewWithData.group_statuses.slice(1),
            makeGroupStatus({ group_id: "g3", group_name: "Travel" }),
          ],
        }),
      ),
    );
    renderWithProviders(<BudgetPage />);

    expect(await screen.findByText("165%")).toBeInTheDocument();
    expect(screen.getByText("Auto & Transport")).toBeInTheDocument();
    expect(screen.queryByText("Travel")).not.toBeInTheDocument();
  });

  it("shows add budget button", async () => {
    server.use(
      http.get("/api/v1/budgets/overview", () =>
        HttpResponse.json(overviewWithData),
      ),
    );
    renderWithProviders(<BudgetPage />);

    await waitFor(() => {
      expect(screen.getByText("Add budget")).toBeInTheDocument();
    });
  });

  it("shows error state", async () => {
    server.use(
      http.get("/api/v1/budgets/overview", () =>
        HttpResponse.json(
          { error: { code: "SERVER_ERROR", message: "Something broke" } },
          { status: 500 },
        ),
      ),
    );

    renderWithProviders(<BudgetPage />);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toBeInTheDocument();
    });
  });

  it("expands group to show categories", async () => {
    server.use(
      http.get("/api/v1/budgets/overview", () =>
        HttpResponse.json(overviewWithData),
      ),
    );

    renderWithProviders(<BudgetPage />);

    expect(await screen.findByText("Food & Dining")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /^Food & Dining/ }));

    expect(screen.getByText("Groceries")).toBeInTheDocument();
    expect(screen.getByText("Dining Out")).toBeInTheDocument();
  });

  it("YTD expand shows YTD categories, including earlier-month-only ones", async () => {
    server.use(
      http.get("/api/v1/budgets/overview", () =>
        HttpResponse.json(overviewWithYtdOnlyCategory),
      ),
    );

    renderWithProviders(<BudgetPage />);

    expect(await screen.findByText("Food & Dining")).toBeInTheDocument();

    fireEvent.click(screen.getByText("Year to date"));
    fireEvent.click(screen.getByRole("button", { name: /^Food & Dining/ }));

    // Fast Food only appears in ytd_categories — proves the YTD view reads
    // it instead of the (unchanged) monthly categories list.
    expect(screen.getByText("Fast Food")).toBeInTheDocument();
    expect(screen.getByText("Groceries")).toBeInTheDocument();
  });

  it("shows delete dialog when clicking remove budget", async () => {
    server.use(
      http.get("/api/v1/budgets/overview", () =>
        HttpResponse.json(overviewWithData),
      ),
    );

    renderWithProviders(<BudgetPage />);

    expect(await screen.findByText("Food & Dining")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /^Food & Dining/ }));

    fireEvent.click(screen.getByText("Remove budget"));

    // The URL names no month, so the page shows the one the server resolved.
    expect(
      screen.getByText("Remove Food & Dining budget for March 2026?"),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Monthly tracking for this group will stop."),
    ).toBeInTheDocument();
  });

  it("deletes the budget when the removal is confirmed", async () => {
    let deleted = "";
    server.use(
      http.get("/api/v1/budgets/overview", () =>
        HttpResponse.json(overviewWithData),
      ),
      http.delete("/api/v1/budgets/:budgetId", ({ params }) => {
        deleted = String(params.budgetId);
        return new HttpResponse(null, { status: 204 });
      }),
    );

    renderWithProviders(<BudgetPage />);

    expect(await screen.findByText("Food & Dining")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /^Food & Dining/ }));
    fireEvent.click(screen.getByText("Remove budget"));
    fireEvent.click(screen.getByRole("button", { name: "Remove Budget" }));

    await waitFor(() => expect(deleted).toBe("b1"));
  });

  it("keeps the edit open and says why when saving fails", async () => {
    server.use(
      http.get("/api/v1/budgets/overview", () =>
        HttpResponse.json(overviewWithData),
      ),
      http.put("/api/v1/budgets/:budgetId", () =>
        HttpResponse.json(
          { error: { code: "LOCKED", message: "March is locked." } },
          { status: 409 },
        ),
      ),
    );

    renderWithProviders(<BudgetPage />);

    fireEvent.click(
      await screen.findByRole("button", { name: /^Food & Dining/ }),
    );
    fireEvent.click(screen.getByText("Edit amount"));
    fireEvent.change(screen.getByLabelText("New budget amount"), {
      target: { value: "600" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save Budget" }));

    expect(await screen.findByText("March is locked.")).toBeInTheDocument();
    expect(screen.getByLabelText("New budget amount")).toHaveValue(600);
  });
});
