import { HttpResponse, http } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import type {
  DashboardResponse,
  LedgerMonthResponse,
  LedgerSettlementResponse,
} from "@/api/generated/model";
import { useIdentityStore } from "@/lib/identity";
import {
  makeLedgerMonth,
  makeLedgerSettlement,
  makeSettleUpData,
} from "@/test/ledger-fixtures";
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
  current_month_transaction_count: 2,
  upload_statuses: [
    {
      person_id: ALICE_ID,
      person_name: "Alice",
      has_uploaded: true,
    },
    {
      person_id: BOB_ID,
      person_name: "Bob",
      has_uploaded: true,
    },
  ],
  household_spending_month: 160.0,
  household_spending_ytd: 160.0,
  // No payments yet: January's gross is unpaid in full, so the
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
      settlement_status: "unpaid",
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
  personal: null,
} satisfies DashboardResponse;

/** Bob owes Alice `amount`. */
function owed(amount: number) {
  return { amount, from_person_id: BOB_ID, to_person_id: ALICE_ID };
}

/** Settle Up's ledger for the current month, whose months the history words. */
function serveLedger(
  months: LedgerMonthResponse[],
  settlements: LedgerSettlementResponse[] = [],
) {
  server.use(
    http.get("/api/v1/settle-up", () =>
      HttpResponse.json(
        makeSettleUpData({ year: 2026, month: 1, months, settlements }),
      ),
    ),
  );
}

const emptyResponse = {
  scope: "household",
  current_person_id: null,
  current_month_year: 2026,
  current_month_month: 3,
  current_month_transaction_count: 0,
  upload_statuses: [
    {
      person_id: ALICE_ID,
      person_name: "Alice",
      has_uploaded: false,
    },
    {
      person_id: BOB_ID,
      person_name: "Bob",
      has_uploaded: false,
    },
  ],
  household_spending_month: 0.0,
  household_spending_ytd: 0.0,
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
  personal: null,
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
        },
        {
          person_id: BOB_ID,
          person_name: "Bob",
          has_uploaded: false,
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

  it("words an unpaid month as Settle Up does", async () => {
    serveLedger([
      makeLedgerMonth({
        year: 2026,
        month: 1,
        charged: owed(20),
        balance: owed(20),
        status: "unpaid",
      }),
    ]);
    renderWithProviders(<DashboardPage />);

    const table = await screen.findByRole("region", { name: "Month History" });
    const january = await within(table).findByRole("row", {
      name: /January 2026/,
    });
    expect(january).toHaveTextContent("$20.00unpaid");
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

  it("words settled, paid, and partly paid months as Settle Up does", async () => {
    serveLedger(
      [
        makeLedgerMonth({ year: 2026, month: 1, charged: owed(20) }),
        makeLedgerMonth({
          year: 2026,
          month: 2,
          charged: owed(50),
          balance: owed(10),
          status: "partially_settled",
        }),
        makeLedgerMonth({
          year: 2026,
          month: 3,
          charged: owed(30),
          // Paid $35 of $30: the balance runs back to Bob.
          balance: {
            amount: 5,
            from_person_id: ALICE_ID,
            to_person_id: BOB_ID,
          },
          status: "partially_settled",
          runs_against_year: true,
        }),
      ],
      [
        makeLedgerSettlement({
          id: "s1",
          from_person_id: BOB_ID,
          to_person_id: ALICE_ID,
          settled_at: "2026-04-02T12:00:00Z",
          portions: [
            { year: 2026, month: 1, amount: 20 },
            { year: 2026, month: 2, amount: 40 },
            { year: 2026, month: 3, amount: 35 },
          ],
        }),
      ],
    );
    server.use(
      http.get("/api/v1/dashboard", () =>
        HttpResponse.json({
          ...dashboardResponse,
          month_history: [3, 2, 1].map((month) => ({
            ...dashboardResponse.month_history[0],
            month,
            is_finalized: month === 1,
          })),
        }),
      ),
    );
    renderWithProviders(<DashboardPage />);

    const table = await screen.findByRole("region", { name: "Month History" });
    const row = (name: RegExp) => within(table).findByRole("row", { name });
    expect(await row(/January 2026/)).toHaveTextContent(
      "No balancesettled Apr 2",
    );
    // January is locked: the lock reads as a word, not an icon alone.
    expect(
      within(table).getByRole("rowheader", { name: /January 2026/ }),
    ).toHaveTextContent("Locked");
    expect(await row(/February 2026/)).toHaveTextContent(
      "$10.00partially settled",
    );
    expect(await row(/March 2026/)).toHaveTextContent(
      "Alice owes $5.00paid Apr 2",
    );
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
      personal: {
        spending_month: 95.0,
        household_share_month: 80.0,
        personal_spending_month: 15.0,
        spending_ytd: 95.0,
        month_history: [
          {
            year: 2026,
            month: 1,
            total_spending: 95.0,
            household_portion: 80.0,
            own_spending: 15.0,
          },
        ],
        budget_alerts: [],
      },
      upload_statuses: [
        {
          person_id: ALICE_ID,
          person_name: "Alice",
          has_uploaded: true,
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
      personal: {
        spending_month: 95.0,
        household_share_month: 80.0,
        personal_spending_month: 15.0,
        spending_ytd: 95.0,
        month_history: [],
        budget_alerts: [
          {
            group_id: "g1",
            group_name: "Food & Dining",
            monthly_budget: 200.0,
            monthly_spent: 185.0,
            health: "near_limit",
          },
        ],
      },
      upload_statuses: [
        {
          person_id: ALICE_ID,
          person_name: "Alice",
          has_uploaded: true,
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
