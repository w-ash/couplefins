import { describe, expect, it, vi } from "vitest";
import { renderWithProviders, screen, userEvent } from "@/test/test-utils";
import { ToolResultCard } from "./ToolResultCard";

const CONFIRM = {
  confirmationStates: {},
  onConfirm: vi.fn(),
  onCancel: vi.fn(),
};

describe("ToolResultCard", () => {
  it("returns null when result is undefined", () => {
    const { container } = renderWithProviders(
      <ToolResultCard
        {...CONFIRM}
        toolCall={{ id: "1", name: "get_settlement_balance", kind: "read" }}
      />,
    );
    expect(container.innerHTML).toBe("");
  });

  it("returns null when isError is true", () => {
    const { container } = renderWithProviders(
      <ToolResultCard
        {...CONFIRM}
        toolCall={{
          id: "1",
          name: "get_settlement_balance",
          kind: "read",
          result: { error: "oops" },
          isError: true,
        }}
      />,
    );
    expect(container.innerHTML).toBe("");
  });

  it("returns null for unknown tool names with an empty result", () => {
    const { container } = renderWithProviders(
      <ToolResultCard
        {...CONFIRM}
        toolCall={{ id: "1", name: "unknown_tool", kind: "read", result: {} }}
      />,
    );
    expect(container.innerHTML).toBe("");
  });

  it("shows a proposed change for confirmation, in its recorded state", async () => {
    const onConfirm = vi.fn();
    const toolCall = {
      id: "1",
      name: "update_budget",
      kind: "write" as const,
      result: {
        status: "pending_confirmation",
        action_id: "act-1",
        description: "Set the Food budget",
        details: { group_name: "Food", amount: 400, scope: "household" },
      },
    };
    const { unmount } = renderWithProviders(
      <ToolResultCard {...CONFIRM} toolCall={toolCall} onConfirm={onConfirm} />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
    expect(onConfirm).toHaveBeenCalledWith("act-1");
    unmount();

    renderWithProviders(
      <ToolResultCard
        {...CONFIRM}
        toolCall={toolCall}
        confirmationStates={{ "act-1": "confirmed" }}
      />,
    );
    expect(screen.getByText("Updated")).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Confirm" }),
    ).not.toBeInTheDocument();
  });

  describe("GenericToolResultCard (default branch)", () => {
    it("renders scalar entries as key/value rows", () => {
      // Summaries arrive pre-stripped — the SSE boundary removes the
      // model-facing user_data tags before the frontend sees values.
      renderWithProviders(
        <ToolResultCard
          {...CONFIRM}
          toolCall={{
            id: "1",
            name: "get_upload_history",
            kind: "read",
            result: {
              total_count: 3,
              person: "Alice",
              is_finalized: false,
            },
          }}
        />,
      );
      expect(screen.getByText("total count")).toBeInTheDocument();
      expect(screen.getByText("3")).toBeInTheDocument();
      expect(screen.getByText("Alice")).toBeInTheDocument();
      expect(screen.getByText("no")).toBeInTheDocument();
    });

    it("renders a list of objects as a compact table", () => {
      renderWithProviders(
        <ToolResultCard
          {...CONFIRM}
          toolCall={{
            id: "1",
            name: "get_upload_history",
            kind: "read",
            result: {
              uploads: [
                {
                  person: "Alice",
                  filename: "march.csv",
                  transaction_count: 47,
                },
                {
                  person: "Bob",
                  filename: "march-bob.csv",
                  transaction_count: 35,
                },
              ],
            },
          }}
        />,
      );
      expect(screen.getByRole("table")).toBeInTheDocument();
      expect(screen.getByText("filename")).toBeInTheDocument();
      expect(screen.getByText("march.csv")).toBeInTheDocument();
      expect(screen.getByText("march-bob.csv")).toBeInTheDocument();
    });

    it("renders scalar lists inline and empty lists as none", () => {
      renderWithProviders(
        <ToolResultCard
          {...CONFIRM}
          toolCall={{
            id: "1",
            name: "get_tags",
            kind: "read",
            result: {
              tags: ["discuss", "shared"],
              unmapped_categories: [],
            },
          }}
        />,
      );
      expect(screen.getByText("discuss, shared")).toBeInTheDocument();
      expect(screen.getByText("none")).toBeInTheDocument();
    });

    it("renders nested objects inline", () => {
      renderWithProviders(
        <ToolResultCard
          {...CONFIRM}
          toolCall={{
            id: "1",
            name: "get_settlement_activity",
            kind: "read",
            result: {
              outstanding: { amount: 147.5, from: "Alice", to: "Bob" },
            },
          }}
        />,
      );
      expect(
        screen.getByText("amount: 147.5 · from: Alice · to: Bob"),
      ).toBeInTheDocument();
    });
  });

  describe("SettlementCard", () => {
    it("renders from/to names and amount", () => {
      renderWithProviders(
        <ToolResultCard
          {...CONFIRM}
          toolCall={{
            id: "1",
            name: "get_settlement_balance",
            kind: "read",
            result: {
              month: "2026-03",
              is_finalized: false,
              balance: { amount: 147.5, from: "Alice", to: "Bob" },
              charged: { amount: 147.5, from: "Alice", to: "Bob" },
              paid: null,
              status: "unpaid",
              uploads: [],
            },
          }}
        />,
      );
      expect(screen.getByText(/Alice owes Bob/)).toBeInTheDocument();
      expect(screen.getByText("$147.50")).toBeInTheDocument();
      expect(screen.getByText("2026-03 settlement")).toBeInTheDocument();
    });

    it("leads with the remaining balance after a partial payment", () => {
      renderWithProviders(
        <ToolResultCard
          {...CONFIRM}
          toolCall={{
            id: "1",
            name: "get_settlement_balance",
            kind: "read",
            result: {
              month: "2026-03",
              is_finalized: false,
              balance: { amount: 47.5, from: "Alice", to: "Bob" },
              charged: { amount: 147.5, from: "Alice", to: "Bob" },
              paid: { amount: 100, from: "Alice", to: "Bob" },
              status: "partially_settled",
              uploads: [],
            },
          }}
        />,
      );
      expect(screen.getByText(/Alice owes Bob/)).toBeInTheDocument();
      expect(screen.getByText("$47.50")).toBeInTheDocument();
      expect(screen.getByText(/before payments/)).toBeInTheDocument();
    });

    it("names the reversed debtor after an overpayment", () => {
      renderWithProviders(
        <ToolResultCard
          {...CONFIRM}
          toolCall={{
            id: "1",
            name: "get_settlement_balance",
            kind: "read",
            result: {
              month: "2026-03",
              is_finalized: false,
              balance: { amount: 10, from: "Bob", to: "Alice" },
              charged: { amount: 50, from: "Alice", to: "Bob" },
              paid: { amount: 60, from: "Alice", to: "Bob" },
              status: "partially_settled",
              uploads: [],
            },
          }}
        />,
      );
      expect(screen.getByText(/Bob owes Alice/)).toBeInTheDocument();
      expect(screen.getByText("$10.00")).toBeInTheDocument();
      expect(screen.getByText(/Alice owed Bob/)).toBeInTheDocument();
    });

    it("shows settled state when the balance is fully paid", () => {
      renderWithProviders(
        <ToolResultCard
          {...CONFIRM}
          toolCall={{
            id: "1",
            name: "get_settlement_balance",
            kind: "read",
            result: {
              month: "2026-03",
              is_finalized: false,
              balance: null,
              charged: { amount: 147.5, from: "Alice", to: "Bob" },
              paid: { amount: 147.5, from: "Alice", to: "Bob" },
              status: "settled",
              uploads: [],
            },
          }}
        />,
      );
      expect(screen.getByText("All settled")).toBeInTheDocument();
      expect(screen.getByText(/Alice owed Bob/)).toBeInTheDocument();
    });

    it("renders status message when no owed amount", () => {
      renderWithProviders(
        <ToolResultCard
          {...CONFIRM}
          toolCall={{
            id: "1",
            name: "get_settlement_balance",
            kind: "read",
            result: {
              month: "2026-03",
              is_finalized: false,
              balance: null,
              charged: null,
              paid: null,
              status: "settled",
              note: "No settlement-relevant charges this month",
              uploads: [],
            },
          }}
        />,
      );
      expect(
        screen.getByText("No settlement-relevant charges this month"),
      ).toBeInTheDocument();
    });

    it("renders the all-months total outstanding with its span", () => {
      renderWithProviders(
        <ToolResultCard
          {...CONFIRM}
          toolCall={{
            id: "1",
            name: "get_settlement_balance",
            kind: "read",
            result: {
              scope: "all_months",
              balance: { amount: 642, from: "Bob", to: "Alice" },
              span: { start: "2026-03", end: "2026-05" },
            },
          }}
        />,
      );
      expect(
        screen.getByText("Total outstanding · 2026-03 to 2026-05"),
      ).toBeInTheDocument();
      expect(screen.getByText(/Bob owes Alice/)).toBeInTheDocument();
      expect(screen.getByText("$642.00")).toBeInTheDocument();
    });

    it("renders the all-months settled status", () => {
      renderWithProviders(
        <ToolResultCard
          {...CONFIRM}
          toolCall={{
            id: "1",
            name: "get_settlement_balance",
            kind: "read",
            result: {
              scope: "all_months",
              balance: null,
              span: null,
              note: "Nothing outstanding — all months are settled",
            },
          }}
        />,
      );
      expect(
        screen.getByText("Nothing outstanding — all months are settled"),
      ).toBeInTheDocument();
    });
  });

  describe("BudgetCard", () => {
    const budgetResult = {
      month: "2026-03",
      scope: "household",
      groups: [
        {
          name: "Food & Dining",
          spent: 742,
          budget: 800,
          health: "near_limit",
        },
        { name: "Travel", spent: 200, budget: 500, health: "on_track" },
        {
          name: "Shopping",
          spent: 350,
          budget: 300,
          health: "over_budget",
        },
      ],
      total_spent: 1292,
      total_budget: 1600,
      over_budget: ["Shopping"],
    };

    it("renders each group with spent/budget", () => {
      renderWithProviders(
        <ToolResultCard
          {...CONFIRM}
          toolCall={{
            id: "1",
            name: "get_budget_overview",
            kind: "read",
            result: budgetResult,
          }}
        />,
      );
      expect(screen.getByText("Food & Dining")).toBeInTheDocument();
      expect(screen.getByText("Travel")).toBeInTheDocument();
      expect(screen.getByText("Shopping")).toBeInTheDocument();
    });

    it("renders total row", () => {
      renderWithProviders(
        <ToolResultCard
          {...CONFIRM}
          toolCall={{
            id: "1",
            name: "get_budget_overview",
            kind: "read",
            result: budgetResult,
          }}
        />,
      );
      expect(screen.getByText("Total")).toBeInTheDocument();
      expect(screen.getByText(/\$1,292\.00/)).toBeInTheDocument();
    });

    it("renders scope label", () => {
      renderWithProviders(
        <ToolResultCard
          {...CONFIRM}
          toolCall={{
            id: "1",
            name: "get_budget_overview",
            kind: "read",
            result: budgetResult,
          }}
        />,
      );
      expect(screen.getByText("2026-03 household budget")).toBeInTheDocument();
    });
  });

  describe("TransactionTableCard", () => {
    const searchResult = {
      total_count: 25,
      showing: 2,
      transactions: [
        {
          date: "2026-03-15",
          merchant: "Whole Foods",
          amount: -83.42,
          category: "Groceries",
          payer: "Alice",
          split: "50/50",
          household: true,
        },
        {
          date: "2026-03-18",
          merchant: "Target",
          amount: -42.0,
          category: "Shopping",
          payer: "Bob",
          split: "70/30",
          household: true,
        },
      ],
    };

    it("renders table with correct columns", () => {
      renderWithProviders(
        <ToolResultCard
          {...CONFIRM}
          toolCall={{
            id: "1",
            name: "search_transactions",
            kind: "read",
            result: searchResult,
          }}
        />,
      );
      expect(screen.getByRole("table")).toBeInTheDocument();
      expect(screen.getByText("Date")).toBeInTheDocument();
      expect(screen.getByText("Merchant")).toBeInTheDocument();
      expect(screen.getByText("Amount")).toBeInTheDocument();
      expect(screen.getByText("Category")).toBeInTheDocument();
    });

    it("renders transaction data", () => {
      renderWithProviders(
        <ToolResultCard
          {...CONFIRM}
          toolCall={{
            id: "1",
            name: "search_transactions",
            kind: "read",
            result: searchResult,
          }}
        />,
      );
      expect(screen.getByText("Whole Foods")).toBeInTheDocument();
      expect(screen.getByText("Target")).toBeInTheDocument();
      expect(screen.getByText("Groceries")).toBeInTheDocument();
    });

    it("shows 'Showing N of M' when truncated", () => {
      renderWithProviders(
        <ToolResultCard
          {...CONFIRM}
          toolCall={{
            id: "1",
            name: "search_transactions",
            kind: "read",
            result: searchResult,
          }}
        />,
      );
      expect(
        screen.getByText("Showing 2 of 25 transactions"),
      ).toBeInTheDocument();
    });

    it("does not show truncation message when all shown", () => {
      renderWithProviders(
        <ToolResultCard
          {...CONFIRM}
          toolCall={{
            id: "1",
            name: "search_transactions",
            kind: "read",
            result: { ...searchResult, total_count: 2 },
          }}
        />,
      );
      expect(screen.queryByText(/Showing/)).not.toBeInTheDocument();
    });
  });

  describe("SpendingByGroupCard", () => {
    it("renders group table with total row", () => {
      renderWithProviders(
        <ToolResultCard
          {...CONFIRM}
          toolCall={{
            id: "1",
            name: "get_spending_by_group",
            kind: "read",
            result: {
              month: "2026-03",
              groups: [
                { name: "Food & Dining", spent: 742 },
                { name: "Travel", spent: 200 },
              ],
              total: 942,
            },
          }}
        />,
      );
      expect(screen.getByText("Food & Dining")).toBeInTheDocument();
      expect(screen.getByText("Travel")).toBeInTheDocument();
      expect(screen.getByText("Total")).toBeInTheDocument();
      expect(screen.getByText("$942.00")).toBeInTheDocument();
    });
  });

  describe("SpendingTrendsCard", () => {
    it("renders year and group count", () => {
      renderWithProviders(
        <ToolResultCard
          {...CONFIRM}
          toolCall={{
            id: "1",
            name: "get_spending_trends",
            kind: "read",
            result: {
              year: 2026,
              groups: [{ name: "Food" }, { name: "Travel" }, { name: "Auto" }],
            },
          }}
        />,
      );
      expect(
        screen.getByText("2026 trends across 3 category groups"),
      ).toBeInTheDocument();
    });
  });

  describe("DashboardStatusCard", () => {
    it("renders upload status for each person", () => {
      renderWithProviders(
        <ToolResultCard
          {...CONFIRM}
          toolCall={{
            id: "1",
            name: "get_dashboard_status",
            kind: "read",
            result: {
              month: "2026-03",
              uploads: [
                { person: "Alice", uploaded: true, count: 47 },
                { person: "Bob", uploaded: false, count: 0 },
              ],
              is_finalized: false,
              transaction_count: 47,
              finalization_warnings: [],
            },
          }}
        />,
      );
      expect(screen.getByText(/Alice.*47 transactions/)).toBeInTheDocument();
      expect(screen.getByText(/Bob.*not uploaded/)).toBeInTheDocument();
    });

    it("shows finalization status", () => {
      renderWithProviders(
        <ToolResultCard
          {...CONFIRM}
          toolCall={{
            id: "1",
            name: "get_dashboard_status",
            kind: "read",
            result: {
              month: "2026-03",
              uploads: [],
              is_finalized: true,
              transaction_count: 82,
              finalization_warnings: [],
            },
          }}
        />,
      );
      expect(
        screen.getByText("82 total transactions (finalized)"),
      ).toBeInTheDocument();
    });

    it("renders finalization warnings", () => {
      renderWithProviders(
        <ToolResultCard
          {...CONFIRM}
          toolCall={{
            id: "1",
            name: "get_dashboard_status",
            kind: "read",
            result: {
              month: "2026-03",
              uploads: [],
              is_finalized: false,
              transaction_count: 82,
              finalization_warnings: ["3 unmapped categories"],
            },
          }}
        />,
      );
      expect(screen.getByText("3 unmapped categories")).toBeInTheDocument();
    });
  });
});
