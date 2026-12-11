import { HttpResponse, http } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import type { DashboardResponse } from "@/api/generated/model";
import { useIdentityStore } from "@/lib/identity";
import { ALICE_ID, BOB_ID } from "@/test/persons";
import { server } from "@/test/server";
import {
  renderWithProviders,
  screen,
  userEvent,
  waitFor,
  within,
} from "../test/test-utils";
import { DashboardPage } from "./DashboardPage";

const dashboardResponse = {
  scope: "household",
  current_person_id: null,
  current_month_year: 2026,
  current_month_month: 1,
  current_month_total_household_spending: 160.0,
  current_month_net_household_spending: 160.0,
  current_month_transaction_count: 2,
  current_month_person_summaries: [
    { person_id: ALICE_ID, total_paid: 100.0, total_share: 80.0 },
    { person_id: BOB_ID, total_paid: 60.0, total_share: 80.0 },
  ],
  current_month_settlement: {
    amount: 20.0,
    from_person_id: BOB_ID,
    to_person_id: ALICE_ID,
  },
  upload_statuses: [
    {
      person_id: ALICE_ID,
      person_name: "Alice",
      has_uploaded: true,
      upload_count: 1,
    },
    {
      person_id: BOB_ID,
      person_name: "Bob",
      has_uploaded: true,
      upload_count: 1,
    },
  ],
  household_spending_month: 160.0,
  household_spending_ytd: 160.0,
  ytd_settlement: {
    amount: 20.0,
    from_person_id: BOB_ID,
    to_person_id: ALICE_ID,
  },
  // No payments yet: January's gross is carried forward in full, so the
  // outstanding balance equals it and YTD-settled is zero.
  ytd_net_settlement: {
    amount: 20.0,
    from_person_id: BOB_ID,
    to_person_id: ALICE_ID,
  },
  ytd_total_settled: 0.0,
  settlement_year: {
    year: 2026,
    charged: { amount: 20.0, from_person_id: BOB_ID, to_person_id: ALICE_ID },
    paid: null,
    balance: { amount: 20.0, from_person_id: BOB_ID, to_person_id: ALICE_ID },
    span: {
      start: { year: 2026, month: 1 },
      end: { year: 2026, month: 1 },
    },
  },
  month_history: [
    {
      year: 2026,
      month: 1,
      total_household_spending: 160.0,
      settlement_amount: 20.0,
      settlement_from_person_id: BOB_ID,
      settlement_to_person_id: ALICE_ID,
      is_finalized: false,
      is_settled: false,
      settlement_status: "carried_forward",
      settlement_remaining: 20.0,
      settled_at: null,
    },
  ],
  persons: [
    { id: ALICE_ID, name: "Alice" },
    { id: BOB_ID, name: "Bob" },
  ],
  unmapped_categories: [],
  is_finalized: false,
  finalized_at: null,
} satisfies DashboardResponse;

const emptyResponse = {
  scope: "household",
  current_person_id: null,
  current_month_year: 2026,
  current_month_month: 3,
  current_month_total_household_spending: 0.0,
  current_month_net_household_spending: 0.0,
  current_month_transaction_count: 0,
  current_month_person_summaries: [
    { person_id: ALICE_ID, total_paid: 0.0, total_share: 0.0 },
    { person_id: BOB_ID, total_paid: 0.0, total_share: 0.0 },
  ],
  current_month_settlement: {
    amount: 0.0,
    from_person_id: ALICE_ID,
    to_person_id: BOB_ID,
  },
  upload_statuses: [
    {
      person_id: ALICE_ID,
      person_name: "Alice",
      has_uploaded: false,
      upload_count: 0,
    },
    {
      person_id: BOB_ID,
      person_name: "Bob",
      has_uploaded: false,
      upload_count: 0,
    },
  ],
  household_spending_month: 0.0,
  household_spending_ytd: 0.0,
  ytd_settlement: null,
  ytd_net_settlement: null,
  ytd_total_settled: 0,
  settlement_year: {
    year: 2026,
    charged: null,
    paid: null,
    balance: null,
    span: null,
  },
  month_history: [],
  persons: [
    { id: ALICE_ID, name: "Alice" },
    { id: BOB_ID, name: "Bob" },
  ],
  unmapped_categories: [],
  is_finalized: false,
  finalized_at: null,
} satisfies DashboardResponse;

describe("DashboardPage", () => {
  beforeEach(() => {
    useIdentityStore.setState({ currentPersonId: ALICE_ID });
    server.use(
      http.get("/api/v1/dashboard", () => HttpResponse.json(dashboardResponse)),
    );
  });

  it("renders settlement card with amount", async () => {
    renderWithProviders(<DashboardPage />);

    await waitFor(() => {
      const owesElements = screen.getAllByText(/owes/);
      expect(owesElements.length).toBeGreaterThanOrEqual(1);
      const amountElements = screen.getAllByText("$20.00");
      expect(amountElements.length).toBeGreaterThanOrEqual(1);
    });
  });

  it("shows upload status indicators", async () => {
    renderWithProviders(<DashboardPage />);

    await waitFor(() => {
      expect(screen.getAllByText("uploaded")).toHaveLength(2);
    });
  });

  it("shows empty state when no data", async () => {
    server.use(
      http.get("/api/v1/dashboard", () => HttpResponse.json(emptyResponse)),
    );

    renderWithProviders(<DashboardPage />);

    await waitFor(() => {
      expect(screen.getByText(/No data for/)).toBeInTheDocument();
      expect(screen.getByText("Upload CSV")).toBeInTheDocument();
    });
  });

  it("renders month history rows", async () => {
    renderWithProviders(<DashboardPage />);

    await waitFor(() => {
      expect(screen.getByText("Month History")).toBeInTheDocument();
      expect(screen.getAllByText("January 2026").length).toBeGreaterThanOrEqual(
        1,
      );
    });
  });

  it("shows household summary stats", async () => {
    renderWithProviders(<DashboardPage />);

    await waitFor(() => {
      expect(screen.getByText("Household spending")).toBeInTheDocument();
      expect(screen.getByText("Household YTD")).toBeInTheDocument();
    });
    // The hero carries the year's balance and payments; no tile repeats them.
    expect(screen.queryByText("YTD balance")).not.toBeInTheDocument();
    expect(screen.queryByText("Settled this year")).not.toBeInTheDocument();
  });

  it("shows partial upload status when only one person uploaded", async () => {
    const partialResponse = {
      ...dashboardResponse,
      upload_statuses: [
        {
          person_id: ALICE_ID,
          person_name: "Alice",
          has_uploaded: true,
          upload_count: 1,
        },
        {
          person_id: BOB_ID,
          person_name: "Bob",
          has_uploaded: false,
          upload_count: 0,
        },
      ],
    };
    server.use(
      http.get("/api/v1/dashboard", () => HttpResponse.json(partialResponse)),
    );

    renderWithProviders(<DashboardPage />);

    await waitFor(() => {
      expect(screen.getByText("uploaded")).toBeInTheDocument();
      expect(screen.getByText("not yet")).toBeInTheDocument();
    });
  });

  it("links each month history row to that month's transactions", async () => {
    renderWithProviders(<DashboardPage />);

    const table = await screen.findByRole("region", { name: "Month History" });
    expect(
      within(table).getByRole("link", { name: "January 2026" }),
    ).toHaveAttribute("href", "/transactions?year=2026&month=1");
  });

  it("shows unsettled month with pending indicator text", async () => {
    const unsettledResponse = {
      ...dashboardResponse,
      month_history: [
        {
          ...dashboardResponse.month_history[0],
          is_settled: false,
          settlement_status: "carried_forward",
          settled_at: null,
        },
      ],
    };
    server.use(
      http.get("/api/v1/dashboard", () => HttpResponse.json(unsettledResponse)),
    );

    renderWithProviders(<DashboardPage />);

    await waitFor(() => {
      const table = screen.getByRole("region", { name: "Month History" });
      if (!table) throw new Error("Expected history container");
      // Assert the formatted amount too — a missing settlement_remaining
      // renders "$NaN", which /owes/ alone would still match.
      expect(within(table).getByText(/owes .*\$20\.00/)).toBeInTheDocument();
      expect(within(table).getByText("· carried forward")).toBeInTheDocument();
    });
  });

  it("shows the year's balance with its covered span in the hero", async () => {
    renderWithProviders(<DashboardPage />);

    await waitFor(() => {
      expect(screen.getByText("Balance for 2026")).toBeInTheDocument();
      expect(screen.getByText("covers January")).toBeInTheDocument();
    });
  });

  it("shows the year's charged and paid working line once paid", async () => {
    server.use(
      http.get("/api/v1/dashboard", () =>
        HttpResponse.json({
          ...dashboardResponse,
          settlement_year: {
            year: 2026,
            charged: {
              amount: 70.0,
              from_person_id: BOB_ID,
              to_person_id: ALICE_ID,
            },
            paid: {
              amount: 50.0,
              from_person_id: BOB_ID,
              to_person_id: ALICE_ID,
            },
            balance: {
              amount: 20.0,
              from_person_id: BOB_ID,
              to_person_id: ALICE_ID,
            },
            span: {
              start: { year: 2026, month: 1 },
              end: { year: 2026, month: 1 },
            },
          },
        } satisfies DashboardResponse),
      ),
    );
    renderWithProviders(<DashboardPage />);

    await waitFor(() => {
      expect(
        screen.getByText("$70.00 charged, $50.00 paid in 2026"),
      ).toBeInTheDocument();
    });
  });

  it("names the year when it is settled", async () => {
    server.use(
      http.get("/api/v1/dashboard", () =>
        HttpResponse.json({
          ...dashboardResponse,
          settlement_year: {
            year: 2026,
            charged: {
              amount: 20.0,
              from_person_id: BOB_ID,
              to_person_id: ALICE_ID,
            },
            paid: {
              amount: 20.0,
              from_person_id: BOB_ID,
              to_person_id: ALICE_ID,
            },
            balance: null,
            span: {
              start: { year: 2026, month: 1 },
              end: { year: 2026, month: 1 },
            },
          },
        } satisfies DashboardResponse),
      ),
    );
    renderWithProviders(<DashboardPage />);

    await waitFor(() => {
      expect(screen.getByText("2026 is settled")).toBeInTheDocument();
    });
  });

  it("shows a settled month as all settled, with partial coverage flagged", async () => {
    // One payment of $30 covered January in full ($20) and part of
    // February ($10 of $50) — statuses derive FIFO oldest-first.
    const ledgerResponse = {
      ...dashboardResponse,
      ytd_total_settled: 30.0,
      ytd_net_settlement: {
        amount: 40.0,
        from_person_id: BOB_ID,
        to_person_id: ALICE_ID,
      },
      settlement_year: {
        year: 2026,
        charged: {
          amount: 70.0,
          from_person_id: BOB_ID,
          to_person_id: ALICE_ID,
        },
        paid: { amount: 30.0, from_person_id: BOB_ID, to_person_id: ALICE_ID },
        balance: {
          amount: 40.0,
          from_person_id: BOB_ID,
          to_person_id: ALICE_ID,
        },
        span: {
          start: { year: 2026, month: 1 },
          end: { year: 2026, month: 2 },
        },
      },
      month_history: [
        {
          year: 2026,
          month: 2,
          total_household_spending: 200.0,
          settlement_amount: 50.0,
          // $50 gross, $40 already applied — the row must show the $10
          // remaining, not the gross.
          settlement_remaining: 10.0,
          settlement_from_person_id: BOB_ID,
          settlement_to_person_id: ALICE_ID,
          is_finalized: false,
          is_settled: false,
          settlement_status: "partially_settled",
          settled_at: "2026-03-01T12:00:00Z",
        },
        {
          year: 2026,
          month: 1,
          total_household_spending: 160.0,
          settlement_amount: 20.0,
          settlement_remaining: 0.0,
          settlement_from_person_id: BOB_ID,
          settlement_to_person_id: ALICE_ID,
          is_finalized: true,
          is_settled: true,
          settlement_status: "settled",
          settled_at: "2026-03-01T12:00:00Z",
        },
      ],
    };
    server.use(
      http.get("/api/v1/dashboard", () => HttpResponse.json(ledgerResponse)),
    );

    renderWithProviders(<DashboardPage />);

    await waitFor(() => {
      const table = screen.getByRole("region", { name: "Month History" });
      if (!table) throw new Error("Expected history container");
      expect(within(table).getByText("All settled")).toBeInTheDocument();
      // January is locked: the lock reads as a word, not an icon alone.
      expect(
        within(table).getByRole("rowheader", { name: /January 2026/ }),
      ).toHaveTextContent("Locked");
      expect(within(table).getByText("· partial")).toBeInTheDocument();
      // Remaining balance, not the $50 gross.
      expect(within(table).getByText(/\$10\.00/)).toBeInTheDocument();
      expect(within(table).queryByText(/\$50\.00/)).not.toBeInTheDocument();
    });
  });

  it("shows scope toggle with three options", async () => {
    renderWithProviders(<DashboardPage />);

    await waitFor(() => {
      expect(screen.getByText("Household")).toBeInTheDocument();
      expect(screen.getByText("My Spending")).toBeInTheDocument();
      expect(screen.getByText("All")).toBeInTheDocument();
    });
  });

  it("shows personal stats when scope is personal", async () => {
    const personalResponse = {
      ...dashboardResponse,
      scope: "personal",
      current_person_id: ALICE_ID,
      my_spending_month: 95.0,
      my_household_share_month: 80.0,
      my_personal_spending_month: 15.0,
      my_spending_ytd: 95.0,
      personal_month_history: [
        {
          year: 2026,
          month: 1,
          total_spending: 95.0,
          household_portion: 80.0,
          own_spending: 15.0,
        },
      ],
      budget_alerts: [],
      upload_statuses: [
        {
          person_id: ALICE_ID,
          person_name: "Alice",
          has_uploaded: true,
          upload_count: 1,
        },
      ],
    };
    server.use(
      http.get("/api/v1/dashboard", () => HttpResponse.json(personalResponse)),
    );

    renderWithProviders(<DashboardPage />);

    // Click "My Spending" tab
    const user = userEvent.setup();
    await waitFor(() => {
      expect(screen.getByText("Household")).toBeInTheDocument();
    });
    await user.click(screen.getByText("My Spending"));

    await waitFor(() => {
      expect(screen.getByText("My spending")).toBeInTheDocument();
      expect(screen.getByText("Household share")).toBeInTheDocument();
      expect(screen.getByText("Personal only")).toBeInTheDocument();
    });
    expect(screen.getByRole("link", { name: "January 2026" })).toHaveAttribute(
      "href",
      "/transactions?year=2026&month=1&scope=personal",
    );
  });

  it("shows budget alerts in personal scope", async () => {
    const personalResponse = {
      ...dashboardResponse,
      scope: "personal",
      current_person_id: ALICE_ID,
      my_spending_month: 95.0,
      my_household_share_month: 80.0,
      my_personal_spending_month: 15.0,
      my_spending_ytd: 95.0,
      personal_month_history: [],
      budget_alerts: [
        {
          group_id: "g1",
          group_name: "Food & Dining",
          monthly_budget: 200.0,
          monthly_spent: 185.0,
          health: "near_limit",
        },
      ],
      upload_statuses: [
        {
          person_id: ALICE_ID,
          person_name: "Alice",
          has_uploaded: true,
          upload_count: 1,
        },
      ],
    };
    server.use(
      http.get("/api/v1/dashboard", () => HttpResponse.json(personalResponse)),
    );

    renderWithProviders(<DashboardPage />);

    const user = userEvent.setup();
    await waitFor(() => {
      expect(screen.getByText("Household")).toBeInTheDocument();
    });
    await user.click(screen.getByText("My Spending"));

    await waitFor(() => {
      expect(screen.getByText("Budget alerts")).toBeInTheDocument();
      expect(screen.getByText("Food & Dining")).toBeInTheDocument();
    });
  });
});
