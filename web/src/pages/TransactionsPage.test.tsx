import { delay, HttpResponse, http } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { useIdentityStore } from "@/lib/identity";
import { makeLedgerMonth, makeLedgerSettlement } from "@/test/ledger-fixtures";
import { ALICE_ID, BOB_ID, PERSONS } from "@/test/persons";
import { server } from "@/test/server";
import { makeTx } from "@/test/transaction-fixtures";
import {
  renderWithProviders,
  screen,
  userEvent,
  waitFor,
  within,
} from "../test/test-utils";
import { TransactionsPage } from "./TransactionsPage";

const reconciliationResponse = {
  start_date: "2026-01-01",
  end_date: "2026-01-31",
  year: 2026,
  month: 1,
  is_finalized: false,
  finalized_at: null,
  total_household_spending: 160.0,
  settlement: { amount: 20.0, from_person_id: BOB_ID, to_person_id: ALICE_ID },
  transaction_count: 2,
  transactions: [
    makeTx({
      id: "tx1",
      date: "2026-01-15",
      merchant: "Restaurant",
      category: "Dining Out",
      amount: -100,
      tags: ["shared"],
      payer_person_id: ALICE_ID,
    }),
    makeTx({
      id: "tx2",
      date: "2026-01-20",
      merchant: "Grocery Store",
      category: "Groceries",
      account: "Amex",
      amount: -60,
      tags: ["shared"],
      payer_person_id: BOB_ID,
    }),
  ],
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
  unmapped_categories: [],
  latest_transaction_month: { year: 2026, month: 1 },
};

const emptyResponse = {
  start_date: "2026-03-01",
  end_date: "2026-03-31",
  year: 2026,
  month: 3,
  is_finalized: false,
  finalized_at: null,
  total_household_spending: 0.0,
  settlement: { amount: 0.0, from_person_id: ALICE_ID, to_person_id: BOB_ID },
  transaction_count: 0,
  transactions: [],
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
  unmapped_categories: [],
  latest_transaction_month: null,
};

// January's $20 in charges has no payments against it — carried forward in
// full, so the month's balance equals its charges.
const settleUpEmptyResponse = {
  year: 2026,
  month: 1,
  years: [
    {
      year: 2026,
      charged: { amount: 20.0, from_person_id: BOB_ID, to_person_id: ALICE_ID },
      paid: null,
      balance: { amount: 20.0, from_person_id: BOB_ID, to_person_id: ALICE_ID },
      span: { start: { year: 2026, month: 1 }, end: { year: 2026, month: 1 } },
    },
  ],
  months: [
    makeLedgerMonth({
      year: 2026,
      month: 1,
      charged: { amount: 20.0, from_person_id: BOB_ID, to_person_id: ALICE_ID },
      balance: { amount: 20.0, from_person_id: BOB_ID, to_person_id: ALICE_ID },
      status: "unpaid",
    }),
  ],
  settlements: [],
  upload_statuses: reconciliationResponse.upload_statuses,
  persons: PERSONS.map((p) => ({ id: p.id, name: p.name })),
  is_finalized: false,
  finalized_at: null,
  transaction_count: 2,
  latest_transaction_month: { year: 2026, month: 1 },
  finalization_warnings: [],
  payer_splits: [],
  payer_group_splits: [],
};

describe("TransactionsPage", () => {
  beforeEach(() => {
    useIdentityStore.setState({ currentPersonId: ALICE_ID });
    server.use(
      http.get("/api/v1/persons/", () => HttpResponse.json(PERSONS)),
      http.get("/api/v1/reconciliation", () =>
        HttpResponse.json(reconciliationResponse),
      ),
      http.get("/api/v1/settle-up", () =>
        HttpResponse.json(settleUpEmptyResponse),
      ),
      http.get("/api/v1/category-groups", () => HttpResponse.json([])),
      http.get("/api/v1/tags", () => HttpResponse.json([])),
    );
  });

  it("renders the three header cards, the balance named for its month", async () => {
    renderWithProviders(<TransactionsPage />, {
      routerProps: { initialEntries: ["/transactions?year=2026&month=1"] },
    });

    await waitFor(() => {
      expect(screen.getByText("January balance")).toBeInTheDocument();
      expect(screen.getByText("Imported")).toBeInTheDocument();
      expect(screen.getByText("In view")).toBeInTheDocument();
    });
  });

  it("Settlement card shows the month's balance after payments, not its charges", async () => {
    // A $1,000 payment against January's $1,350.00 in charges leaves $350.00.
    server.use(
      http.get("/api/v1/settle-up", () =>
        HttpResponse.json({
          ...settleUpEmptyResponse,
          months: [
            makeLedgerMonth({
              year: 2026,
              month: 1,
              charged: {
                amount: 1350.0,
                from_person_id: ALICE_ID,
                to_person_id: BOB_ID,
              },
              paid: {
                amount: 1000.0,
                from_person_id: ALICE_ID,
                to_person_id: BOB_ID,
              },
              balance: {
                amount: 350.0,
                from_person_id: ALICE_ID,
                to_person_id: BOB_ID,
              },
              status: "partially_settled",
            }),
          ],
          settlements: [
            makeLedgerSettlement({
              id: "s1",
              amount: 1000.0,
              from_person_id: ALICE_ID,
              to_person_id: BOB_ID,
              method: "Venmo",
              settled_at: "2026-01-25T00:00:00Z",
              created_at: "2026-01-25T00:00:00Z",
              portions: [{ year: 2026, month: 1, amount: 1000.0 }],
            }),
          ],
        }),
      ),
    );
    renderWithProviders(<TransactionsPage />);

    await waitFor(() => {
      expect(screen.getByText(/Alice owes Bob \$350\.00/)).toBeInTheDocument();
    });
    expect(
      screen.queryByText(/Alice owes Bob \$1,350\.00/),
    ).not.toBeInTheDocument();
    expect(
      screen.getByText(/\$1,350\.00 charged · \$1,000\.00 paid/),
    ).toBeInTheDocument();
  });

  it("multi-month range never claims Settled — prompts to select a single month", async () => {
    renderWithProviders(<TransactionsPage />, {
      routerProps: {
        initialEntries: [
          "/transactions?startDate=2026-01-01&endDate=2026-02-28",
        ],
      },
    });

    await waitFor(() => {
      expect(
        screen.getByText("Select a single month to see settlement balance"),
      ).toBeInTheDocument();
    });
    expect(screen.queryByText("Settled")).not.toBeInTheDocument();
  });

  it("does not claim Settled while the settle-up query is loading", async () => {
    server.use(
      http.get("/api/v1/settle-up", () => new Promise<never>(() => {})),
    );
    renderWithProviders(<TransactionsPage />);

    await waitFor(() => {
      expect(
        screen.getByText(/2 transactions · \$160\.00 imported/),
      ).toBeInTheDocument();
    });
    expect(screen.getByText("Loading balance...")).toBeInTheDocument();
    expect(screen.queryByText("Settled")).not.toBeInTheDocument();
  });

  it("renders the Imported card with tx count and total throughput", async () => {
    renderWithProviders(<TransactionsPage />);

    await waitFor(() => {
      expect(
        screen.getByText(/2 transactions · \$160\.00 imported/),
      ).toBeInTheDocument();
    });
  });

  it("highlights settlement-linked rows with the HandCoins icon", async () => {
    server.use(
      http.get("/api/v1/reconciliation", () =>
        HttpResponse.json({
          ...reconciliationResponse,
          transaction_count: 3,
          transactions: [
            ...reconciliationResponse.transactions,
            makeTx({
              id: "tx-stl",
              date: "2026-01-25",
              merchant: "Venmo Transfer",
              category: "Cash & ATM",
              amount: -1000,
              tags: ["settlement"],
              payer_person_id: ALICE_ID,
              payer_percentage: 100,
              household: false,
              is_settlement: true,
            }),
          ],
        }),
      ),
    );
    renderWithProviders(<TransactionsPage />);

    await waitFor(() => {
      expect(screen.getByText("Venmo Transfer")).toBeInTheDocument();
    });
    expect(
      screen.getByLabelText("Linked settlement payment"),
    ).toBeInTheDocument();
  });

  it("Settlement quick-filter chip narrows the table to settlement rows", async () => {
    server.use(
      http.get("/api/v1/reconciliation", () =>
        HttpResponse.json({
          ...reconciliationResponse,
          transaction_count: 3,
          transactions: [
            ...reconciliationResponse.transactions,
            makeTx({
              id: "tx-stl",
              date: "2026-01-25",
              merchant: "Venmo Transfer",
              category: "Cash & ATM",
              amount: -1000,
              tags: ["settlement"],
              payer_person_id: ALICE_ID,
              payer_percentage: 100,
              household: false,
              is_settlement: true,
            }),
          ],
        }),
      ),
    );
    renderWithProviders(<TransactionsPage />);

    await waitFor(() => {
      expect(screen.getByText("Venmo Transfer")).toBeInTheDocument();
    });

    // The Settlement headline button is inside an <article> (Card); the chip
    // is in the filter row. Scope to the chip via its count badge text.
    const chip = screen
      .getAllByRole("button", { name: /Settlement/i })
      .find((el) => within(el).queryByText("1") !== null);
    if (!chip) throw new Error("Settlement filter chip not found");
    await userEvent.click(chip);

    await waitFor(() => {
      expect(screen.getByText("Venmo Transfer")).toBeInTheDocument();
      expect(screen.queryByText("Restaurant")).not.toBeInTheDocument();
      expect(screen.queryByText("Grocery Store")).not.toBeInTheDocument();
    });
  });

  it("renders transaction table rows", async () => {
    renderWithProviders(<TransactionsPage />);

    await waitFor(() => {
      expect(screen.getByText("Restaurant")).toBeInTheDocument();
      expect(screen.getByText("Grocery Store")).toBeInTheDocument();
    });
  });

  it("names the payer and split under the merchant, for phones", async () => {
    renderWithProviders(<TransactionsPage />);
    const merchantCell = (await screen.findByText("Restaurant")).closest("td");
    if (!merchantCell) throw new Error("merchant cell not found");
    expect(merchantCell).toHaveTextContent("Alice50%");
  });

  it("ignores malformed amount params instead of filtering everything out", async () => {
    renderWithProviders(<TransactionsPage />, {
      routerProps: { initialEntries: ["/transactions?minAmt=abc"] },
    });

    await waitFor(() => {
      expect(screen.getByText("Restaurant")).toBeInTheDocument();
      expect(screen.getByText("Grocery Store")).toBeInTheDocument();
    });
  });

  it("shows empty state when no transactions", async () => {
    server.use(
      http.get("/api/v1/reconciliation", () =>
        HttpResponse.json(emptyResponse),
      ),
    );

    renderWithProviders(<TransactionsPage />);

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: /No transactions for/ }),
      ).toBeInTheDocument();
    });
  });

  it("filters to transactions I spotted for my partner via the Spotted segment", async () => {
    const spottedDataset = {
      ...reconciliationResponse,
      transaction_count: 3,
      transactions: [
        ...reconciliationResponse.transactions,
        makeTx({
          id: "tx3",
          date: "2026-01-22",
          merchant: "Parking Ticket",
          category: "Parking & Tolls",
          amount: -45,
          tags: ["bob"],
          payer_person_id: ALICE_ID,
          payer_percentage: 0,
          household: false,
        }),
      ],
    };
    server.use(
      http.get("/api/v1/reconciliation", () =>
        HttpResponse.json(spottedDataset),
      ),
    );

    renderWithProviders(<TransactionsPage />);

    await waitFor(() => {
      expect(screen.getByText("Parking Ticket")).toBeInTheDocument();
    });

    const spottedSegment = screen.getByRole("radio", { name: /^Spotted/ });
    await userEvent.click(spottedSegment);

    await waitFor(() => {
      expect(screen.getByText("Parking Ticket")).toBeInTheDocument();
      expect(screen.queryByText("Restaurant")).not.toBeInTheDocument();
      expect(screen.queryByText("Grocery Store")).not.toBeInTheDocument();
    });

    expect(screen.getByText(/1 of 3 · Spotted/)).toBeInTheDocument();
  });

  it("badges transfer-category rows and keeps them out of the In view total", async () => {
    server.use(
      http.get("/api/v1/reconciliation", () =>
        HttpResponse.json({
          ...reconciliationResponse,
          transaction_count: 3,
          transactions: [
            ...reconciliationResponse.transactions,
            makeTx({
              id: "tx-cc",
              date: "2026-01-28",
              merchant: "Chase Card Payment",
              category: "Credit Card Payment",
              amount: -4000,
              payer_person_id: ALICE_ID,
              payer_percentage: 100,
              household: false,
              is_transfer: true,
            }),
          ],
        }),
      ),
    );
    renderWithProviders(<TransactionsPage />);

    await waitFor(() => {
      expect(screen.getByText("Chase Card Payment")).toBeInTheDocument();
    });
    expect(
      screen.getByTitle(/Transfer — money movement, not spending/),
    ).toBeInTheDocument();
    // In view sums spending only: $100 + $60, not the $4,000 payment.
    expect(screen.getByText("$160.00")).toBeInTheDocument();
    expect(
      screen.getByText(/3 transactions · \$4,160\.00 imported/),
    ).toBeInTheDocument();
  });

  it("saves an edit only from the Save button, not from Enter in Notes", async () => {
    let body: unknown;
    server.use(
      http.patch("/api/v1/transactions/tx1", async ({ request }) => {
        body = await request.json();
        return HttpResponse.json(reconciliationResponse.transactions[0]);
      }),
    );
    renderWithProviders(<TransactionsPage />);
    await userEvent.click(await screen.findByText("Restaurant"));

    const notes = screen.getByLabelText("Notes");
    await userEvent.type(notes, "Birthday{Enter}dinner");
    expect(notes).toHaveValue("Birthday\ndinner");
    expect(body).toBeUndefined();

    await userEvent.click(screen.getByRole("button", { name: "Save Changes" }));
    await waitFor(() => expect(body).toEqual({ notes: "Birthday\ndinner" }));
  });

  it("shows the server's reason when it refuses an amount", async () => {
    const reason = "amount: Value error, amount of a trillion or more";
    server.use(
      http.patch("/api/v1/transactions/tx1", () =>
        HttpResponse.json(
          { error: { code: "VALIDATION_ERROR", message: reason } },
          { status: 422 },
        ),
      ),
    );
    renderWithProviders(<TransactionsPage />);
    await userEvent.click(await screen.findByText("Restaurant"));

    const amount = screen.getByLabelText("Amount");
    await userEvent.clear(amount);
    await userEvent.type(amount, "1000000000000");
    await userEvent.click(screen.getByRole("button", { name: "Save Changes" }));

    expect(await screen.findByText(reason)).toBeInTheDocument();
  });

  it("refuses an amount with more than two decimals", async () => {
    renderWithProviders(<TransactionsPage />);
    await userEvent.click(await screen.findByText("Restaurant"));

    const amount = screen.getByLabelText("Amount");
    await userEvent.clear(amount);
    await userEvent.type(amount, "-42.255");
    expect(
      screen.getByText("Enter dollars and cents, like -42.25"),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save Changes" })).toBeDisabled();

    await userEvent.type(amount, "{Backspace}");
    expect(screen.queryByText(/Enter dollars and cents/)).toBeNull();
    expect(screen.getByRole("button", { name: "Save Changes" })).toBeEnabled();
  });

  it("opens a row from the keyboard, and returns focus to it on close", async () => {
    const user = userEvent.setup();
    renderWithProviders(<TransactionsPage />);
    const row = await screen.findByRole("button", { name: "Restaurant" });

    row.focus();
    await user.keyboard("{Enter}");
    expect(row).toHaveAttribute("aria-expanded", "true");
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(row).toHaveAttribute("aria-expanded", "false");
    expect(row).toHaveFocus();
  });

  it("opens a row without taking focus, and clears a discuss flag in one tap", async () => {
    let body: unknown;
    server.use(
      http.get("/api/v1/reconciliation", () =>
        HttpResponse.json({
          ...reconciliationResponse,
          transactions: [
            {
              ...reconciliationResponse.transactions[0],
              tags: ["shared", "discuss"],
            },
          ],
        }),
      ),
      http.patch("/api/v1/transactions/tx1", async ({ request }) => {
        body = await request.json();
        return HttpResponse.json(reconciliationResponse.transactions[0]);
      }),
    );
    renderWithProviders(<TransactionsPage />);
    await userEvent.click(await screen.findByText("Restaurant"));

    expect(screen.getByLabelText("Date")).not.toHaveFocus();
    await userEvent.click(
      screen.getByRole("button", { name: "Mark discussed" }),
    );
    await waitFor(() => expect(body).toEqual({ tags: ["shared"] }));
  });

  it("bulk-edits the split and tags of the selected rows in one review", async () => {
    let update: unknown;
    let tags: unknown;
    const order: string[] = [];
    server.use(
      http.patch("/api/v1/transactions/bulk-update", async ({ request }) => {
        update = await request.json();
        order.push("update");
        return HttpResponse.json({ updated_count: 2 });
      }),
      http.post("/api/v1/transactions/bulk-tags", async ({ request }) => {
        tags = await request.json();
        await delay(20);
        order.push("tags");
        return HttpResponse.json({ updated_count: 2 });
      }),
    );
    renderWithProviders(<TransactionsPage />);
    await screen.findByText("Restaurant");
    await userEvent.click(screen.getByRole("button", { name: "Bulk Edit" }));
    await userEvent.click(screen.getByLabelText("Select all"));
    await userEvent.type(screen.getByLabelText("Split"), "60");
    const tagInput = within(screen.getByRole("toolbar")).getAllByRole(
      "combobox",
    )[1];
    await userEvent.type(tagInput, "trip{ArrowDown}{Enter}");
    await userEvent.click(
      screen.getByRole("button", { name: "Review Changes" }),
    );

    expect(screen.getByText("Set split to 60%")).toBeInTheDocument();
    expect(screen.getByText("Add tags: trip")).toBeInTheDocument();
    await userEvent.click(
      screen.getByRole("button", { name: "Apply Changes" }),
    );

    expect(
      await screen.findByText("Updated split, tags on 2 transactions"),
    ).toBeInTheDocument();
    expect(update).toEqual({
      transaction_ids: ["tx2", "tx1"],
      payer_percentage: 60,
    });
    expect(tags).toEqual({
      transaction_ids: ["tx2", "tx1"],
      action: "add",
      tags: ["trip"],
    });
    expect(order).toEqual(["update", "tags"]);
  });

  it("says the joint account pays for an advance and offers no split", async () => {
    server.use(
      http.get("/api/v1/reconciliation", () =>
        HttpResponse.json({
          ...reconciliationResponse,
          transactions: [
            makeTx({
              id: "tx-advance",
              merchant: "Appliance Store",
              tags: ["joint"],
              payer_person_id: ALICE_ID,
              payer_percentage: 100,
              is_advance: true,
              shares: { [ALICE_ID]: 50, [BOB_ID]: 50 },
            }),
          ],
        }),
      ),
    );
    renderWithProviders(<TransactionsPage />);

    expect(await screen.findByText("Joint account pays")).toBeInTheDocument();
    expect(screen.queryByText("100%")).not.toBeInTheDocument();
    await userEvent.click(screen.getByText("Appliance Store"));
    expect(
      await screen.findByText(/remove the joint tag and save first/),
    ).toBeInTheDocument();
    expect(document.getElementById("tx-split")).toBeNull();
    expect(screen.queryByText("Scope")).not.toBeInTheDocument();
  });

  describe("joint rows", () => {
    const jointRow = makeTx({
      id: "tx-joint",
      date: "2026-01-22",
      merchant: "Water Utility",
      category: "Utilities",
      account: "Joint Checking",
      amount: -80,
      payer_person_id: null,
      is_joint: true,
      payer_percentage: 100,
      shares: { [ALICE_ID]: 50, [BOB_ID]: 50 },
    });
    const deposit = makeTx({
      id: "tx-dep",
      date: "2026-01-23",
      merchant: "Transfer In",
      category: "Deposit",
      account: "Joint Checking",
      amount: 500,
      payer_person_id: null,
      is_joint: true,
      shares: { [ALICE_ID]: 50, [BOB_ID]: 50 },
      depositor_person_id: null,
    });

    function serveJoint() {
      server.use(
        http.get("/api/v1/reconciliation", () =>
          HttpResponse.json({
            ...reconciliationResponse,
            transaction_count: 4,
            transactions: [
              ...reconciliationResponse.transactions,
              jointRow,
              deposit,
            ],
          }),
        ),
      );
    }

    it("shows a Joint badge with the account instead of a payer", async () => {
      serveJoint();
      renderWithProviders(<TransactionsPage />);

      expect(await screen.findAllByText("Joint · Joint Checking")).toHaveLength(
        2,
      );
      // Each joint row marks itself twice: in Paid by, and under the merchant for phones.
      expect(
        screen.getAllByTitle(
          "Joint account — outside settlement; shares by owner",
        ),
      ).toHaveLength(4);
    });

    it("offers owner shares, not the split editor, on a joint row", async () => {
      serveJoint();
      renderWithProviders(<TransactionsPage />);
      await userEvent.click(await screen.findByText("Water Utility"));

      expect(await screen.findByLabelText(/Alice/)).toHaveValue(50);
      expect(screen.getByLabelText(/Bob/)).toHaveValue(50);
      expect(
        screen.getByRole("button", { name: "Reset to 50/50" }),
      ).toBeInTheDocument();
      expect(document.getElementById("tx-split")).toBeNull();
      expect(screen.queryByText("Scope")).not.toBeInTheDocument();
      expect(screen.queryByLabelText("Depositor")).not.toBeInTheDocument();
    });

    it("keeps owner shares complementary and submits them", async () => {
      serveJoint();
      let body: unknown;
      server.use(
        http.patch("/api/v1/transactions/tx-joint", async ({ request }) => {
          body = await request.json();
          return HttpResponse.json(jointRow);
        }),
      );
      renderWithProviders(<TransactionsPage />);
      await userEvent.click(await screen.findByText("Water Utility"));

      const alice = await screen.findByLabelText(/Alice/);
      await userEvent.clear(alice);
      await userEvent.type(alice, "70");
      expect(screen.getByLabelText(/Bob/)).toHaveValue(30);

      await userEvent.click(
        screen.getByRole("button", { name: "Save Changes" }),
      );
      await waitFor(() =>
        expect(body).toEqual({
          owner_shares: { [ALICE_ID]: 70, [BOB_ID]: 30 },
        }),
      );
    });

    it("resets an override to 50/50 by sending null", async () => {
      server.use(
        http.get("/api/v1/reconciliation", () =>
          HttpResponse.json({
            ...reconciliationResponse,
            transaction_count: 3,
            transactions: [
              ...reconciliationResponse.transactions,
              {
                ...jointRow,
                owner_shares: { [ALICE_ID]: 70, [BOB_ID]: 30 },
                shares: { [ALICE_ID]: 70, [BOB_ID]: 30 },
              },
            ],
          }),
        ),
      );
      let body: unknown;
      server.use(
        http.patch("/api/v1/transactions/tx-joint", async ({ request }) => {
          body = await request.json();
          return HttpResponse.json(jointRow);
        }),
      );
      renderWithProviders(<TransactionsPage />);
      await userEvent.click(await screen.findByText("Water Utility"));
      await userEvent.click(
        screen.getByRole("button", { name: "Reset to 50/50" }),
      );
      await userEvent.click(
        screen.getByRole("button", { name: "Save Changes" }),
      );
      await waitFor(() => expect(body).toEqual({ owner_shares: null }));
    });

    it("picks a depositor on a joint credit", async () => {
      serveJoint();
      let body: unknown;
      server.use(
        http.patch("/api/v1/transactions/tx-dep", async ({ request }) => {
          body = await request.json();
          return HttpResponse.json(deposit);
        }),
      );
      renderWithProviders(<TransactionsPage />);
      await userEvent.click(await screen.findByText("Transfer In"));

      const select = screen.getByLabelText("Depositor");
      expect(select).toHaveValue("");
      await userEvent.selectOptions(select, "Bob");
      await userEvent.click(
        screen.getByRole("button", { name: "Save Changes" }),
      );
      await waitFor(() =>
        expect(body).toEqual({ depositor_person_id: BOB_ID }),
      );
    });

    it("counts unassigned deposits in a filter chip", async () => {
      serveJoint();
      renderWithProviders(<TransactionsPage />);
      const chip = await screen.findByRole("button", {
        name: /Unassigned deposits/,
      });
      expect(within(chip).getByText("1")).toBeInTheDocument();
      await userEvent.click(chip);

      await waitFor(() => {
        expect(screen.getByText("Transfer In")).toBeInTheDocument();
        expect(screen.queryByText("Water Utility")).not.toBeInTheDocument();
        expect(screen.queryByText("Restaurant")).not.toBeInTheDocument();
      });
    });

    it("hides owner-share bulk controls unless every selected row is joint", async () => {
      serveJoint();
      renderWithProviders(<TransactionsPage />);
      await screen.findByText("Water Utility");
      await userEvent.click(screen.getByRole("button", { name: "Bulk Edit" }));

      const rowCheckbox = (merchant: string) => {
        const row = screen.getByText(merchant).closest("tr");
        if (!row) throw new Error(`row for ${merchant} not found`);
        return within(row).getByRole("checkbox");
      };

      await userEvent.click(rowCheckbox("Water Utility"));
      expect(await screen.findByLabelText(/Alice/)).toBeInTheDocument();
      expect(screen.queryByLabelText("Split")).not.toBeInTheDocument();

      await userEvent.click(rowCheckbox("Restaurant"));
      expect(screen.queryByLabelText(/Alice/)).not.toBeInTheDocument();
      expect(screen.getByLabelText("Split")).toBeInTheDocument();
    });
  });
});
