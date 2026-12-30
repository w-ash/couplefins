import { fireEvent } from "@testing-library/react";
import { HttpResponse, http } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { useIdentityStore } from "@/lib/identity";
import { ALICE, ALICE_ID, BOB, BOB_ID } from "@/test/persons";
import { server } from "@/test/server";
import {
  renderWithProviders,
  screen,
  userEvent,
  waitFor,
  within,
} from "@/test/test-utils";
import { UploadPage } from "./UploadPage";

const persons = [
  { ...ALICE, adjustment_account: "adj-1" },
  { ...BOB, adjustment_account: "adj-2" },
];

const accounts = {
  accounts: [
    {
      id: "a1",
      name: "Joint Checking",
      kind: "personal",
      owner_person_id: ALICE_ID,
      hand_entered: false,
    },
    {
      id: "a2",
      name: "Joint Checking",
      kind: "personal",
      owner_person_id: BOB_ID,
      hand_entered: false,
    },
    {
      id: "a3",
      name: "Alice Visa",
      kind: "personal",
      owner_person_id: ALICE_ID,
      hand_entered: false,
    },
    {
      id: "a4",
      name: "Household Pool",
      kind: "joint",
      owner_person_id: null,
      hand_entered: false,
    },
    {
      id: "a5",
      name: "Escrow",
      kind: "joint",
      owner_person_id: null,
      hand_entered: true,
    },
  ],
};

const previewResponseAllNew = {
  new_transactions: [
    {
      date: "2026-01-15",
      merchant: "Trader Joe's",
      category: "Groceries",
      amount: -50.0,
      household: true,
      payer_percentage: 50,
    },
    {
      date: "2026-01-16",
      merchant: "Netflix",
      category: "Streaming",
      amount: -15.99,
      household: false,
      payer_percentage: 100,
    },
  ],
  unchanged_count: 0,
  skipped_adjustment_count: 0,
  changed_transactions: [],
  removed_transactions: [],
  unmapped_categories: [],
  uncounted_advances: [],
};

const previewResponseNothingNew = {
  new_transactions: [],
  unchanged_count: 3,
  skipped_adjustment_count: 0,
  changed_transactions: [],
  removed_transactions: [],
  unmapped_categories: [],
  uncounted_advances: [],
};

const previewResponseWithRemovals = {
  new_transactions: [],
  unchanged_count: 2,
  skipped_adjustment_count: 0,
  changed_transactions: [],
  removed_transactions: [
    {
      date: "2026-01-16",
      merchant: "Gas Station",
      category: "Gas",
      amount: -30.0,
      household: true,
      payer_percentage: 50,
    },
  ],
  unmapped_categories: [],
  uncounted_advances: [],
};

const previewResponseWithChanges = {
  new_transactions: [],
  unchanged_count: 1,
  skipped_adjustment_count: 0,
  changed_transactions: [
    {
      existing_id: "tx-123",
      incoming: {
        date: "2026-01-15",
        merchant: "Updated Store",
        category: "Groceries",
        amount: -50.0,
        household: true,
        payer_percentage: 50,
      },
      existing: {
        date: "2026-01-15",
        merchant: "Old Store",
        category: "Groceries",
        amount: -50.0,
        household: true,
        payer_percentage: 50,
      },
      diffs: [
        {
          field_name: "merchant",
          old_value: "Old Store",
          new_value: "Updated Store",
        },
      ],
    },
  ],
  removed_transactions: [],
  unmapped_categories: [],
  uncounted_advances: [],
};

const VALID_CSV_CONTENT =
  "Date,Merchant,Category,Account,Original Statement,Notes,Amount,Tags\n2026-01-15,Test,Cat,Chase,TEST,,-50,shared\n";

function setFileAndSubmit() {
  const fileInput = document.querySelector(
    'input[type="file"]',
  ) as HTMLInputElement;
  const file = new File([VALID_CSV_CONTENT], "test.csv", {
    type: "text/csv",
  });
  fireEvent.change(fileInput, { target: { files: [file] } });
  const form = fileInput.closest("form") as HTMLFormElement;
  fireEvent.submit(form);
}

describe("UploadPage", () => {
  beforeEach(() => {
    useIdentityStore.setState({ currentPersonId: ALICE_ID });
    server.use(
      http.get("/api/v1/persons/", () => HttpResponse.json(persons)),
      http.get("/api/v1/uploads/history", () =>
        HttpResponse.json({ entries: [] }),
      ),
      http.get("/api/v1/settings/accounts", () =>
        HttpResponse.json({ accounts: [] }),
      ),
      http.get("/api/v1/settings/settlement-merchants", () =>
        HttpResponse.json([]),
      ),
    );
  });

  it("renders the upload form", () => {
    renderWithProviders(<UploadPage />);
    expect(screen.getByText("Upload Transactions")).toBeInTheDocument();
    expect(
      screen.getByText("Drop your CSV here, or click to browse"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Preview CSV" }),
    ).toBeInTheDocument();
  });

  it("disables preview button when no file selected", () => {
    renderWithProviders(<UploadPage />);
    const button = screen.getByRole("button", { name: "Preview CSV" });
    expect(button).toBeDisabled();
  });

  it("shows new transactions preview with confirm button", async () => {
    server.use(
      http.post("/api/v1/uploads/preview", () =>
        HttpResponse.json(previewResponseAllNew),
      ),
    );

    renderWithProviders(<UploadPage />);
    setFileAndSubmit();

    await waitFor(() => {
      expect(screen.getByText("2 new transactions")).toBeInTheDocument();
    });

    expect(
      screen.getByRole("button", { name: "Confirm Import" }),
    ).toBeInTheDocument();
  });

  it("counts and badges joint-account rows in the preview", async () => {
    const joint = {
      date: "2026-01-17",
      merchant: "Water Utility",
      category: "Utilities",
      amount: -80.0,
      household: true,
      payer_percentage: 100,
      is_joint: true,
    };
    server.use(
      http.post("/api/v1/uploads/preview", () =>
        HttpResponse.json({
          ...previewResponseAllNew,
          new_transactions: [
            ...previewResponseAllNew.new_transactions,
            joint,
            { ...joint, merchant: "Internet" },
          ],
        }),
      ),
    );

    renderWithProviders(<UploadPage />);
    setFileAndSubmit();

    expect(
      await screen.findByText("1 household, 1 personal, 2 joint"),
    ).toBeInTheDocument();
    expect(screen.getAllByText("Joint").length).toBeGreaterThanOrEqual(2);
  });

  it("lists five new rows and shows the rest in place on request", async () => {
    const rows = Array.from({ length: 7 }, (_, i) => ({
      ...previewResponseAllNew.new_transactions[0],
      merchant: `Shop ${i + 1}`,
    }));
    server.use(
      http.post("/api/v1/uploads/preview", () =>
        HttpResponse.json({ ...previewResponseAllNew, new_transactions: rows }),
      ),
    );
    renderWithProviders(<UploadPage />);
    setFileAndSubmit();

    const more = await screen.findByRole("button", { name: "Show 2 more" });
    expect(screen.queryByText("Shop 6")).not.toBeInTheDocument();
    fireEvent.click(more);
    // Each row shows twice: as a phone card and as a table row.
    expect(screen.getAllByText("Shop 7")).toHaveLength(2);
    fireEvent.click(screen.getByRole("button", { name: "Show fewer" }));
    expect(screen.queryByText("Shop 7")).not.toBeInTheDocument();
  });

  it("lists every row that confirming would remove", async () => {
    const removed = Array.from({ length: 7 }, (_, i) => ({
      ...previewResponseWithRemovals.removed_transactions[0],
      merchant: `Gone ${i + 1}`,
    }));
    server.use(
      http.post("/api/v1/uploads/preview", () =>
        HttpResponse.json({
          ...previewResponseWithRemovals,
          removed_transactions: removed,
        }),
      ),
    );
    renderWithProviders(<UploadPage />);
    setFileAndSubmit();

    expect(await screen.findByText("Gone 7")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /more/ })).toBeNull();
  });

  it.each([
    ["new rows", previewResponseAllNew],
    ["nothing new", previewResponseNothingNew],
  ])(
    "warns of joint purchases that count nowhere, with %s",
    async (_, base) => {
      server.use(
        http.post("/api/v1/uploads/preview", () =>
          HttpResponse.json({
            ...base,
            uncounted_advances: [
              {
                date: "2026-01-15",
                merchant: "Appliance Store",
                category: "Credit Card Payment",
                amount: -900,
                household: true,
                payer_percentage: 100,
                is_joint: false,
              },
            ],
          }),
        ),
      );
      renderWithProviders(<UploadPage />);
      setFileAndSubmit();

      const title = await screen.findByText(
        "1 joint purchase won't count as spending",
      );
      expect(title.closest('[role="status"]')).toHaveTextContent(
        /Appliance Store.*Credit Card Payment/,
      );
    },
  );

  it("shows nothing-to-import message when all unchanged", async () => {
    server.use(
      http.post("/api/v1/uploads/preview", () =>
        HttpResponse.json(previewResponseNothingNew),
      ),
    );

    renderWithProviders(<UploadPage />);
    setFileAndSubmit();

    await waitFor(() => {
      expect(
        screen.getByText(/All transactions already imported/),
      ).toBeInTheDocument();
    });

    expect(
      screen.queryByRole("button", { name: "Confirm Import" }),
    ).not.toBeInTheDocument();
  });

  it("shows removed transactions with confirm button when rows disappear", async () => {
    server.use(
      http.post("/api/v1/uploads/preview", () =>
        HttpResponse.json(previewResponseWithRemovals),
      ),
    );

    renderWithProviders(<UploadPage />);
    setFileAndSubmit();

    await waitFor(() => {
      expect(screen.getByText("No Longer in CSV")).toBeInTheDocument();
    });

    expect(screen.getByText("Gas Station")).toBeInTheDocument();
    expect(screen.getByText("Removed")).toBeInTheDocument();
    // Removals alone are importable — not "Already Up to Date".
    expect(
      screen.queryByText(/All transactions already imported/),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Confirm Import" }),
    ).toBeInTheDocument();
  });

  it("shows removed stat and settlement warnings after upload", async () => {
    server.use(
      http.post("/api/v1/uploads/preview", () =>
        HttpResponse.json(previewResponseWithRemovals),
      ),
      http.post("/api/v1/uploads/", () =>
        HttpResponse.json(
          {
            upload_id: "u1",
            filename: "test.csv",
            new_count: 0,
            updated_count: 0,
            skipped_count: 2,
            removed_count: 1,
            skipped_adjustment_count: 0,
            unmapped_categories: [],
            warnings: [
              "Removed transaction Gas Station (2026-01-16) was linked to a settlement — the link was removed",
            ],
          },
          { status: 201 },
        ),
      ),
    );

    renderWithProviders(<UploadPage />);
    setFileAndSubmit();

    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: "Confirm Import" }),
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Confirm Import" }));
    await waitFor(() => {
      expect(screen.getByText("Upload Complete")).toBeInTheDocument();
    });

    expect(screen.getByText("Removed")).toBeInTheDocument();
    expect(screen.getByText("Unchanged").nextElementSibling).toHaveTextContent(
      "2",
    );
    expect(screen.getByText("1 warning")).toBeInTheDocument();
    expect(screen.getByText(/linked to a settlement/)).toBeInTheDocument();
  });

  it("shows skipped adjustment note in preview", async () => {
    server.use(
      http.post("/api/v1/uploads/preview", () =>
        HttpResponse.json({
          ...previewResponseAllNew,
          skipped_adjustment_count: 3,
        }),
      ),
    );

    renderWithProviders(<UploadPage />);
    setFileAndSubmit();

    await waitFor(() => {
      expect(screen.getByText(/3 adjustment rows skipped/)).toBeInTheDocument();
    });
  });

  it("shows review step with checkboxes when changes detected", async () => {
    server.use(
      http.post("/api/v1/uploads/preview", () =>
        HttpResponse.json(previewResponseWithChanges),
      ),
    );

    renderWithProviders(<UploadPage />);
    setFileAndSubmit();

    await waitFor(() => {
      expect(screen.getByText("Review Changes")).toBeInTheDocument();
    });

    expect(screen.getByText("Accept All")).toBeInTheDocument();
    expect(screen.getByText("Reject All")).toBeInTheDocument();
    expect(screen.getByText("Old Store")).toBeInTheDocument();
    // "Updated Store" appears in both the merchant label and the diff new value
    expect(screen.getAllByText("Updated Store")).toHaveLength(2);
    const checkbox = screen.getByRole("checkbox");
    expect(checkbox).toBeChecked();
  });

  it("shows upload history entries", async () => {
    server.use(
      http.get("/api/v1/uploads/history", () =>
        HttpResponse.json({
          entries: [
            {
              upload_id: "u1",
              person_id: ALICE_ID,
              person_name: "Alice",
              filename: "march-2026.csv",
              uploaded_at: new Date().toISOString(),
              transaction_count: 47,
              household_count: 23,
              date_range_start: "2026-03-01",
              date_range_end: "2026-03-31",
            },
          ],
        }),
      ),
    );

    renderWithProviders(<UploadPage />);

    expect(await screen.findByText("march-2026.csv")).toBeInTheDocument();
    expect(screen.getByText("Past Uploads")).toBeInTheDocument();
    expect(screen.getByText("47 transactions")).toBeInTheDocument();
    expect(screen.getByText("23 household")).toBeInTheDocument();
  });

  it("shows empty state when no upload history", async () => {
    renderWithProviders(<UploadPage />);

    await waitFor(() => {
      expect(screen.getByText("No uploads yet.")).toBeInTheDocument();
    });
  });

  it("shows error with role=alert on preview failure", async () => {
    server.use(
      http.post("/api/v1/uploads/preview", () =>
        HttpResponse.json(
          { error: { message: "Invalid CSV format" } },
          { status: 400 },
        ),
      ),
    );

    renderWithProviders(<UploadPage />);
    setFileAndSubmit();

    await waitFor(() => {
      const alert = screen.getByRole("alert");
      expect(alert).toHaveTextContent("Invalid CSV format");
    });
  });

  it("shows the server's reason when it refuses the import", async () => {
    const reason =
      "accepted_change_ids.0: Input should be a valid UUID, invalid length: found 1";
    server.use(
      http.post("/api/v1/uploads/preview", () =>
        HttpResponse.json(previewResponseWithRemovals),
      ),
      http.post("/api/v1/uploads/", () =>
        HttpResponse.json(
          { error: { code: "VALIDATION_ERROR", message: reason } },
          { status: 422 },
        ),
      ),
    );

    renderWithProviders(<UploadPage />);
    setFileAndSubmit();
    fireEvent.click(
      await screen.findByRole("button", { name: "Confirm Import" }),
    );

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(reason);
    });
  });

  it("disables Preview button when CSV headers are invalid", async () => {
    renderWithProviders(<UploadPage />);

    const fileInput = document.querySelector(
      'input[type="file"]',
    ) as HTMLInputElement;
    const badCsv = new File(["Name,Email\nJohn,john@test.com"], "bad.csv", {
      type: "text/csv",
    });
    fireEvent.change(fileInput, { target: { files: [badCsv] } });

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Missing required columns",
      );
    });

    const previewButton = screen.getByRole("button", { name: "Preview CSV" });
    expect(previewButton).toBeDisabled();
  });

  it("clears header error when valid file is selected", async () => {
    renderWithProviders(<UploadPage />);

    const fileInput = document.querySelector(
      'input[type="file"]',
    ) as HTMLInputElement;

    // Select invalid file
    const badCsv = new File(["Name,Email\n"], "bad.csv", {
      type: "text/csv",
    });
    fireEvent.change(fileInput, { target: { files: [badCsv] } });

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Missing required columns",
      );
    });

    // Select valid file
    const goodCsv = new File(
      [
        "Date,Merchant,Category,Account,Original Statement,Notes,Amount,Tags\n2026-01-15,Test,Cat,Chase,TEST,,-50,shared\n",
      ],
      "good.csv",
      { type: "text/csv" },
    );
    fireEvent.change(fileInput, { target: { files: [goodCsv] } });

    await waitFor(() => {
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    });

    const previewButton = screen.getByRole("button", { name: "Preview CSV" });
    expect(previewButton).toBeEnabled();
  });

  it("renders step indicator on initial load", () => {
    renderWithProviders(<UploadPage />);
    expect(
      screen.getByRole("navigation", { name: "Upload progress" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Select file")).toBeInTheDocument();
    expect(screen.getByText("Preview")).toBeInTheDocument();
    expect(screen.getByText("Done")).toBeInTheDocument();
  });

  it("shows the confirmed card with its counts after upload", async () => {
    server.use(
      http.post("/api/v1/uploads/preview", () =>
        HttpResponse.json(previewResponseAllNew),
      ),
      http.post("/api/v1/uploads/", () =>
        HttpResponse.json(
          {
            upload_id: "u1",
            filename: "test.csv",
            new_count: 2,
            updated_count: 0,
            skipped_count: 0,
            removed_count: 0,
            skipped_adjustment_count: 0,
            unmapped_categories: [],
            warnings: [],
          },
          { status: 201 },
        ),
      ),
    );

    renderWithProviders(<UploadPage />);
    setFileAndSubmit();

    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: "Confirm Import" }),
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Confirm Import" }));
    await waitFor(() => {
      expect(screen.getByText("Upload Complete")).toBeInTheDocument();
    });

    expect(
      screen.getByRole("heading", { name: "Upload Complete" }),
    ).toBeInTheDocument();
    expect(screen.getByText("New").nextElementSibling).toHaveTextContent("2");
    expect(
      screen.getByText("January 2026 · 1 household, 1 personal"),
    ).toBeInTheDocument();
  });

  it("shows Review transactions link with correct month", async () => {
    server.use(
      http.post("/api/v1/uploads/preview", () =>
        HttpResponse.json(previewResponseAllNew),
      ),
      http.post("/api/v1/uploads/", () =>
        HttpResponse.json(
          {
            upload_id: "u1",
            filename: "test.csv",
            new_count: 2,
            updated_count: 0,
            skipped_count: 0,
            removed_count: 0,
            skipped_adjustment_count: 0,
            unmapped_categories: [],
            warnings: [],
          },
          { status: 201 },
        ),
      ),
    );

    renderWithProviders(<UploadPage />);
    setFileAndSubmit();

    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: "Confirm Import" }),
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Confirm Import" }));
    await waitFor(() => {
      expect(screen.getByText("Review transactions")).toBeInTheDocument();
    });

    const link = screen.getByText("Review transactions").closest("a");
    expect(link).toHaveAttribute("href", "/transactions?year=2026&month=1");
  });

  it("shows partner upload prompt when partner hasn't uploaded", async () => {
    server.use(
      http.post("/api/v1/uploads/preview", () =>
        HttpResponse.json(previewResponseAllNew),
      ),
      http.post("/api/v1/uploads/", () =>
        HttpResponse.json(
          {
            upload_id: "u1",
            filename: "test.csv",
            new_count: 2,
            updated_count: 0,
            skipped_count: 0,
            removed_count: 0,
            skipped_adjustment_count: 0,
            unmapped_categories: [],
            warnings: [],
          },
          { status: 201 },
        ),
      ),
    );

    renderWithProviders(<UploadPage />);
    setFileAndSubmit();

    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: "Confirm Import" }),
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Confirm Import" }));
    await waitFor(() => {
      expect(screen.getByText("Upload Complete")).toBeInTheDocument();
    });

    expect(
      screen.getByRole("button", { name: /Upload Bob's CSV/ }),
    ).toBeInTheDocument();
  });

  it("hides partner prompt when partner has uploaded for same month", async () => {
    server.use(
      http.get("/api/v1/uploads/history", () =>
        HttpResponse.json({
          entries: [
            {
              upload_id: "u2",
              person_id: BOB_ID,
              person_name: "Bob",
              filename: "jan-2026.csv",
              uploaded_at: new Date().toISOString(),
              transaction_count: 30,
              household_count: 15,
              date_range_start: "2026-01-01",
              date_range_end: "2026-01-31",
            },
          ],
        }),
      ),
      http.post("/api/v1/uploads/preview", () =>
        HttpResponse.json(previewResponseAllNew),
      ),
      http.post("/api/v1/uploads/", () =>
        HttpResponse.json(
          {
            upload_id: "u1",
            filename: "test.csv",
            new_count: 2,
            updated_count: 0,
            skipped_count: 0,
            removed_count: 0,
            skipped_adjustment_count: 0,
            unmapped_categories: [],
            warnings: [],
          },
          { status: 201 },
        ),
      ),
    );

    renderWithProviders(<UploadPage />);
    setFileAndSubmit();

    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: "Confirm Import" }),
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Confirm Import" }));
    await waitFor(() => {
      expect(screen.getByText("Upload Complete")).toBeInTheDocument();
    });

    expect(
      screen.queryByRole("button", { name: /Upload Bob's CSV/ }),
    ).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Settle up" })).toHaveAttribute(
      "href",
      "/settle?year=2026&month=1",
    );
  });

  it("renders multi-line server errors as a list", async () => {
    server.use(
      http.post("/api/v1/uploads/preview", () =>
        HttpResponse.json(
          {
            error: {
              message:
                'Row 2 (Starbucks): invalid amount "abc"\nRow 5 (Amazon): invalid date "2026-13-01"',
            },
          },
          { status: 422 },
        ),
      ),
    );

    renderWithProviders(<UploadPage />);
    setFileAndSubmit();

    await waitFor(() => {
      const alert = screen.getByRole("alert");
      expect(alert).toHaveTextContent("Row 2 (Starbucks)");
      expect(alert).toHaveTextContent("Row 5 (Amazon)");
    });

    const listItems = screen.getByRole("alert").querySelectorAll("li");
    expect(listItems).toHaveLength(2);
  });

  it("holds the settlement merchants below the accounts", async () => {
    renderWithProviders(<UploadPage />);
    const sections = await screen.findAllByRole("region");
    expect(
      sections
        .map((section) => section.getAttribute("aria-labelledby"))
        .slice(-2),
    ).toEqual(["accounts", "settlement-merchants"]);
  });

  describe("accounts", () => {
    beforeEach(() => {
      server.use(
        http.get("/api/v1/settings/accounts", () =>
          HttpResponse.json(accounts),
        ),
      );
    });

    async function accountsSection() {
      const heading = await screen.findByRole("heading", { name: "Accounts" });
      const section = heading.closest("section");
      if (!section) throw new Error("accounts section not found");
      return within(section);
    }

    it("groups account labels and shows owners or the joint mark", async () => {
      renderWithProviders(<UploadPage />);
      const section = await accountsSection();

      expect(await section.findByText("Joint Checking")).toBeInTheDocument();
      const row = (name: string) => {
        const li = section.getByText(name).closest("li");
        if (!li) throw new Error(`row for ${name} not found`);
        return within(li);
      };
      // One row per label, with both uploaders.
      expect(section.getAllByText("Joint Checking")).toHaveLength(1);
      expect(row("Joint Checking").getByText("Alice")).toBeInTheDocument();
      expect(row("Joint Checking").getByText("Bob")).toBeInTheDocument();
      expect(
        row("Joint Checking").getByRole("button", { name: /Mark joint/ }),
      ).toBeInTheDocument();
      expect(row("Household Pool").getByText("Joint")).toBeInTheDocument();
      expect(
        row("Household Pool").getByRole("button", { name: /Unmark/ }),
      ).toBeInTheDocument();
    });

    it("marks a label joint after confirmation", async () => {
      let body: unknown;
      server.use(
        http.post("/api/v1/settings/accounts/joint", async ({ request }) => {
          body = await request.json();
          return HttpResponse.json(accounts.accounts[3], { status: 201 });
        }),
      );
      renderWithProviders(<UploadPage />);
      const section = await accountsSection();

      await userEvent.click(
        await section.findByRole("button", {
          name: "Mark joint Joint Checking",
        }),
      );
      const dialog = await screen.findByRole("dialog");
      expect(dialog).toHaveTextContent(/move out of settlement/);
      expect(dialog).toHaveTextContent(/collapse to one/);
      await userEvent.click(
        within(dialog).getByRole("button", { name: "Mark joint" }),
      );

      await waitFor(() => expect(body).toEqual({ label: "Joint Checking" }));
    });

    it("shows the refusal when the month is finalized", async () => {
      server.use(
        http.post("/api/v1/settings/accounts/joint", () =>
          HttpResponse.json(
            { error: { code: "FINALIZED", message: "January is finalized" } },
            { status: 409 },
          ),
        ),
      );
      renderWithProviders(<UploadPage />);
      const section = await accountsSection();

      await userEvent.click(
        await section.findByRole("button", {
          name: "Mark joint Joint Checking",
        }),
      );
      const dialog = await screen.findByRole("dialog");
      await userEvent.click(
        within(dialog).getByRole("button", { name: "Mark joint" }),
      );

      expect(
        await within(dialog).findByText("January is finalized"),
      ).toBeVisible();
    });

    it("unmarks a joint label", async () => {
      let url = "";
      server.use(
        http.delete("/api/v1/settings/accounts/joint/:label", ({ request }) => {
          url = new URL(request.url).pathname;
          return new HttpResponse(null, { status: 204 });
        }),
      );
      renderWithProviders(<UploadPage />);
      const section = await accountsSection();

      await userEvent.click(
        await section.findByRole("button", { name: "Unmark Household Pool" }),
      );
      const dialog = await screen.findByRole("dialog");
      expect(dialog).toHaveTextContent(/back to the partner who uploaded/);
      await userEvent.click(
        within(dialog).getByRole("button", { name: "Unmark" }),
      );

      await waitFor(() =>
        expect(url).toBe("/api/v1/settings/accounts/joint/Household%20Pool"),
      );
    });

    it("shows a hand-entered account with no action", async () => {
      renderWithProviders(<UploadPage />);
      const section = await accountsSection();

      expect(await section.findByText("Hand-entered")).toBeInTheDocument();
      expect(
        section.queryByRole("button", { name: /Escrow/ }),
      ).not.toBeInTheDocument();
    });

    it("encodes a label with a space and # in the unmark URL", async () => {
      let rawUrl = "";
      server.use(
        http.get("/api/v1/settings/accounts", () =>
          HttpResponse.json({
            accounts: [
              {
                id: "a9",
                name: "Pool #2",
                kind: "joint",
                owner_person_id: null,
                hand_entered: false,
              },
            ],
          }),
        ),
        http.delete("/api/v1/settings/accounts/joint/:label", ({ request }) => {
          rawUrl = request.url;
          return HttpResponse.json(accounts);
        }),
      );
      renderWithProviders(<UploadPage />);
      const section = await accountsSection();

      await userEvent.click(
        await section.findByRole("button", { name: "Unmark Pool #2" }),
      );
      const dialog = await screen.findByRole("dialog");
      await userEvent.click(
        within(dialog).getByRole("button", { name: "Unmark" }),
      );

      await waitFor(() =>
        expect(new URL(rawUrl).pathname).toBe(
          "/api/v1/settings/accounts/joint/Pool%20%232",
        ),
      );
    });
  });
});
