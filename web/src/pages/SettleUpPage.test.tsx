import { HttpResponse, http } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import type {
  LedgerMonthResponse,
  LedgerSettlementResponse,
  SettleUpDataResponse,
} from "@/api/generated/model";
import { localISODate } from "@/lib/format";
import { useIdentityStore } from "@/lib/identity";
import {
  makeLedgerMonth,
  makeLedgerSettlement,
  makePayerSplit,
  makeSettleUpData,
} from "@/test/ledger-fixtures";
import { ALICE_ID, BOB_ID, PERSONS } from "@/test/persons";
import { server } from "@/test/server";
import {
  renderWithProviders,
  screen,
  userEvent,
  waitFor,
  within,
} from "../test/test-utils";
import { SettleUpPage } from "./SettleUpPage";

// Fixtures ride the current year so the year-scoped hero resolves the same
// way every year the suite runs. The figures are illustrative: rent is
// settled 1:1 each month, so every month swings to Alice's favor.
const Y = new Date().getFullYear();

const uploadedStatuses = [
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
];

const aliceOwesBob = (amount: number) => ({
  amount,
  from_person_id: ALICE_ID,
  to_person_id: BOB_ID,
});
const bobOwesAlice = (amount: number) => ({
  amount,
  from_person_id: BOB_ID,
  to_person_id: ALICE_ID,
});

// One $1,500 rent settlement (Alice's half of the rent Check), one portion at
// its rent month.
function rentSettlement(
  id: string,
  month: number,
  overrides: Partial<LedgerSettlementResponse> = {},
): LedgerSettlementResponse {
  return makeLedgerSettlement({
    id,
    amount: 1500.0,
    from_person_id: ALICE_ID,
    to_person_id: BOB_ID,
    method: "venmo",
    settled_at: `${Y}-04-26T12:00:00Z`,
    created_at: `${Y}-04-26T12:00:00Z`,
    portions: [{ year: Y, month, amount: 1500.0 }],
    ...overrides,
  });
}

function venmoLeg(id: string, date: string, amount: number, payer: string) {
  return {
    id,
    date,
    merchant: "Venmo",
    amount,
    payer_person_id: payer,
    category: "Transfers",
    score: 90,
    match_reasons: ["amount match"],
  };
}

function makeMonth(
  overrides: Partial<LedgerMonthResponse>,
): LedgerMonthResponse {
  return makeLedgerMonth({ year: Y, month: 1, ...overrides });
}

// The acceptance numbers: Jan 25.00 / Feb 1,200.00 / Mar 150.00,
// year 1,375.00 — every month's direction matches the year's, so no row
// names a person.
const productionResponse = makeSettleUpData({
  year: Y,
  month: 1,
  years: [
    {
      year: Y,
      charged: aliceOwesBob(3125.0),
      paid: aliceOwesBob(4500.0),
      balance: bobOwesAlice(1375.0),
      span: { start: { year: Y, month: 1 }, end: { year: Y, month: 3 } },
    },
  ],
  months: [
    makeMonth({
      month: 1,
      charged: aliceOwesBob(1475.0),
      paid: aliceOwesBob(1500.0),
      balance: bobOwesAlice(25.0),
      status: "partially_settled",
    }),
    makeMonth({
      month: 2,
      charged: aliceOwesBob(300.0),
      paid: aliceOwesBob(1500.0),
      balance: bobOwesAlice(1200.0),
      status: "partially_settled",
    }),
    makeMonth({
      month: 3,
      charged: aliceOwesBob(1350.0),
      paid: aliceOwesBob(1500.0),
      balance: bobOwesAlice(150.0),
      status: "partially_settled",
    }),
  ],
  settlements: [
    rentSettlement("r1", 1),
    rentSettlement("r2", 2),
    rentSettlement("r3", 3),
  ],
  upload_statuses: uploadedStatuses,
  transaction_count: 40,
  latest_transaction_month: { year: Y, month: 3 },
  payer_splits: [
    makePayerSplit({
      payer_person_id: BOB_ID,
      fronted: 3000.0,
      their_share: 1500.0,
      partner_share: 1500.0,
      transaction_count: 1,
    }),
    makePayerSplit({
      payer_person_id: ALICE_ID,
      fronted: 50.0,
      their_share: 25.0,
      partner_share: 25.0,
      transaction_count: 2,
    }),
  ],
});

// Last year's December still carries $80 — scoped behind its own year tab.
const crossYearResponse = {
  ...productionResponse,
  years: [
    {
      year: Y - 1,
      charged: aliceOwesBob(80.0),
      paid: null,
      balance: aliceOwesBob(80.0),
      span: {
        start: { year: Y - 1, month: 12 },
        end: { year: Y - 1, month: 12 },
      },
    },
    ...productionResponse.years,
  ],
  months: [
    makeMonth({
      year: Y - 1,
      month: 12,
      charged: aliceOwesBob(80.0),
      balance: aliceOwesBob(80.0),
      status: "carried_forward",
    }),
    ...productionResponse.months,
  ],
};

// Everything paid off: the year still shows its charges but owes nothing.
const allSettledResponse = {
  ...productionResponse,
  years: [
    {
      year: Y,
      charged: aliceOwesBob(3125.0),
      paid: aliceOwesBob(3125.0),
      balance: null,
      span: { start: { year: Y, month: 1 }, end: { year: Y, month: 3 } },
    },
  ],
  months: productionResponse.months.map((m) =>
    makeMonth({ ...m, balance: null, status: "settled" }),
  ),
};

const emptyResponse = {
  ...productionResponse,
  years: [],
  months: [],
  settlements: [],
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
  transaction_count: 0,
  latest_transaction_month: null,
  payer_splits: [],
};

const emptyWithPriorDataResponse = {
  ...emptyResponse,
  latest_transaction_month: { year: Y, month: 2 },
};

// Echo the requested year/month back so any drill-down month resolves as
// "ready" — mirrors the real API, whose month-scoped fields follow params.
function serveSettleUp(fixture: SettleUpDataResponse) {
  server.use(
    http.get("/api/v1/settle-up", ({ request }) => {
      const url = new URL(request.url);
      return HttpResponse.json({
        ...fixture,
        year: Number(url.searchParams.get("year")),
        month: Number(url.searchParams.get("month")),
      });
    }),
  );
}

function monthsCard() {
  return within(screen.getByRole("region", { name: "Months" }));
}

describe("SettleUpPage", () => {
  beforeEach(() => {
    useIdentityStore.setState({ currentPersonId: ALICE_ID });
    server.use(http.get("/api/v1/persons/", () => HttpResponse.json(PERSONS)));
    server.use(
      http.get("/api/v1/settlements/candidates", () => HttpResponse.json([])),
    );
    serveSettleUp(productionResponse);
  });

  it("shows the year balance with its charged/paid working line", async () => {
    renderWithProviders(<SettleUpPage />);

    await waitFor(() => {
      expect(screen.getByRole("radio", { name: String(Y) })).toBeChecked();
    });

    const hero = within(
      screen.getByRole("region", { name: "Settlement summary" }),
    );
    expect(hero.getByText("$1,375.00")).toBeInTheDocument();
    expect(hero.getByText("Bob")).toBeInTheDocument();
    expect(hero.getByText("Alice")).toBeInTheDocument();
    expect(hero.getByText("covers Jan–Mar")).toBeInTheDocument();
    expect(
      hero.getByText(`$3,125.00 charged, $4,500.00 paid in ${Y}`),
    ).toBeInTheDocument();
  });

  it("lists the year's months oldest first as bare amounts", async () => {
    renderWithProviders(<SettleUpPage />);

    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: new RegExp(`January ${Y}`) }),
      ).toBeInTheDocument();
    });

    const rows = monthsCard()
      .getAllByRole("button")
      .filter((el) => /^[A-Z][a-z]+ \d{4}/.test(el.textContent ?? ""));
    expect(
      rows.map((el) => el.textContent?.match(/^[A-Z][a-z]+ \d{4}/)?.[0]),
    ).toEqual([`January ${Y}`, `February ${Y}`, `March ${Y}`]);

    // Every month runs with the year's direction — bare amounts, no names.
    const january = rows[0];
    expect(january.textContent).toContain("$25.00");
    expect(january.textContent).not.toContain("owes");
    expect(rows[1].textContent).toContain("$1,200.00");
    expect(rows[2].textContent).toContain("$150.00");
  });

  it("names the person only on a month that runs against the year", async () => {
    const withSwungMonth = {
      ...productionResponse,
      months: [
        ...productionResponse.months,
        makeMonth({
          month: 4,
          charged: aliceOwesBob(120.0),
          balance: aliceOwesBob(120.0),
          status: "carried_forward",
          runs_against_year: true,
        }),
      ],
    };
    serveSettleUp(withSwungMonth);

    renderWithProviders(<SettleUpPage />);

    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: new RegExp(`April ${Y}`) }),
      ).toBeInTheDocument();
    });

    const april = screen.getByRole("button", {
      name: new RegExp(`April ${Y}`),
    });
    expect(april.textContent).toContain("Alice");
    expect(april.textContent).toContain("owes");
    expect(april.textContent).toContain("$120.00");
    // The other rows stay bare.
    const january = screen.getByRole("button", {
      name: new RegExp(`January ${Y}`),
    });
    expect(january.textContent).not.toContain("owes");
  });

  it("states the same figure in the month row and its drill-down Summary", async () => {
    renderWithProviders(<SettleUpPage />, {
      routerProps: { initialEntries: [`/settle?year=${Y}&month=1`] },
    });

    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: new RegExp(`January ${Y}`) }),
      ).toHaveAttribute("aria-expanded", "true");
    });

    const january = screen.getByRole("button", {
      name: new RegExp(`January ${Y}`),
    });
    expect(january.textContent).toContain("$25.00");

    // The Summary narrative reads the same months[] entry as the row.
    await waitFor(() => {
      expect(screen.getByText("Summary")).toBeInTheDocument();
    });
    expect(screen.getByText(/Bob owes Alice \$25\.00/)).toBeInTheDocument();
  });

  it("states each settlement once: the months it covers, the payer, the amount", async () => {
    renderWithProviders(<SettleUpPage />);

    await waitFor(() => {
      expect(screen.getByText("Settlement History")).toBeInTheDocument();
    });

    const history = within(
      screen.getByRole("table", { name: "Settlement History" }),
    );
    expect(history.getByText("January")).toBeInTheDocument();
    expect(history.getByText("February")).toBeInTheDocument();
    expect(history.getByText("March")).toBeInTheDocument();
    // Three rows, each stating its amount and payer exactly once.
    expect(history.getAllByText("$1,500.00")).toHaveLength(3);
    expect(history.getAllByText("Alice")).toHaveLength(3);
    // Phones hide the payer and date columns; the period cell says them.
    expect(history.getAllByText("Alice · Apr 26 · venmo")).toHaveLength(3);
    // A lone portion equals the settlement, so it carries no amount of its own.
    expect(history.queryByText(/→/)).not.toBeInTheDocument();
    // Nor is a single-portion row expandable.
    expect(history.queryByRole("button", { expanded: false })).toBeNull();
  });

  it("shows a catch-up lump's portions month by month", async () => {
    const withLump = {
      ...productionResponse,
      settlements: [
        ...productionResponse.settlements,
        rentSettlement("lump", 1, {
          amount: 800.0,
          portions: [
            { year: Y, month: 1, amount: 500.0 },
            { year: Y, month: 2, amount: 300.0 },
          ],
        }),
      ],
    };
    serveSettleUp(withLump);

    const user = userEvent.setup();
    renderWithProviders(<SettleUpPage />);

    const period = await screen.findByRole("button", { name: "Jan, Feb" });
    expect(period).toHaveAttribute("aria-expanded", "false");

    await user.click(period);

    expect(screen.getByText("$500.00 → Jan")).toBeInTheDocument();
    expect(screen.getByText("$300.00 → Feb")).toBeInTheDocument();
  });

  it("points a negative portion back at the month it took value from", async () => {
    const withMixedLump = {
      ...productionResponse,
      settlements: [
        ...productionResponse.settlements,
        rentSettlement("mixed", 1, {
          amount: 800.0,
          portions: [
            { year: Y, month: 1, amount: 900.0 },
            { year: Y, month: 2, amount: -100.0 },
          ],
        }),
      ],
    };
    serveSettleUp(withMixedLump);

    const user = userEvent.setup();
    renderWithProviders(<SettleUpPage />);

    await user.click(await screen.findByRole("button", { name: "Jan, Feb" }));

    expect(screen.getByText("$900.00 → Jan")).toBeInTheDocument();
    expect(screen.getByText("$100.00 ← Feb")).toBeInTheDocument();
  });

  it("rescopes the hero, months, and history when another year is selected", async () => {
    const user = userEvent.setup();
    serveSettleUp(crossYearResponse);

    renderWithProviders(<SettleUpPage />);

    await waitFor(() => {
      expect(screen.getByRole("radio", { name: String(Y) })).toBeChecked();
    });

    await user.click(screen.getByRole("radio", { name: String(Y - 1) }));

    const hero = within(
      screen.getByRole("region", { name: "Settlement summary" }),
    );
    expect(hero.getByText("$80.00")).toBeInTheDocument();
    expect(hero.getByText("covers December")).toBeInTheDocument();
    expect(hero.queryByText("$1,375.00")).not.toBeInTheDocument();

    expect(
      screen.getByRole("button", { name: new RegExp(`December ${Y - 1}`) }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: new RegExp(`March ${Y}`) }),
    ).not.toBeInTheDocument();

    // No settlement's portions touch the previous year.
    expect(screen.queryByText("Settlement History")).not.toBeInTheDocument();
  });

  it("waives only after the dialog is confirmed", async () => {
    const user = userEvent.setup();
    let waived: Record<string, unknown> | null = null;
    server.use(
      http.post("/api/v1/settlements/waive", async ({ request }) => {
        waived = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json(
          { settlement: {}, warnings: [] },
          { status: 201 },
        );
      }),
    );

    renderWithProviders(<SettleUpPage />);

    await waitFor(() => {
      expect(screen.getByText(`Waive Bob's ${Y} balance`)).toBeInTheDocument();
    });
    expect(
      screen.getByText(
        `Clears $1,375.00 from ${Y} only. Undo by deleting the waiver.`,
      ),
    ).toBeInTheDocument();
    // Rejected vocabulary never appears.
    expect(screen.queryByText(/forgiven/i)).not.toBeInTheDocument();

    // Opening the dialog fires nothing.
    await user.click(screen.getByRole("button", { name: "Waive Balance" }));
    const dialog = screen.getByRole("dialog");
    expect(
      within(dialog).getByText(
        `Bob owes Alice $1,375.00 for ${Y}. Waiving clears it; other years stay open.`,
      ),
    ).toBeInTheDocument();
    expect(waived).toBeNull();

    // Cancel fires nothing.
    await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(waived).toBeNull();

    // Confirming posts the selected year.
    await user.click(screen.getByRole("button", { name: "Waive Balance" }));
    await user.click(
      within(screen.getByRole("dialog")).getByRole("button", {
        name: "Waive Balance",
      }),
    );

    await waitFor(() => {
      expect(waived).not.toBeNull();
    });
    expect(waived).toMatchObject({
      waive_year: Y,
      from_person_id: BOB_ID,
      to_person_id: ALICE_ID,
    });
  });

  it("records the linked settlement's covered months", async () => {
    const user = userEvent.setup();
    let recorded: Record<string, unknown> | null = null;
    server.use(
      http.get("/api/v1/settlements/candidates", () =>
        HttpResponse.json([
          {
            id: "t1",
            date: `${Y}-04-26`,
            merchant: "Venmo",
            amount: -1375.0,
            payer_person_id: BOB_ID,
            category: "Transfers",
            score: 90,
            match_reasons: ["amount match"],
          },
          {
            id: "t2",
            date: `${Y}-04-26`,
            merchant: "Venmo",
            amount: 1375.0,
            payer_person_id: ALICE_ID,
            category: "Transfers",
            score: 90,
            match_reasons: ["amount match"],
          },
        ]),
      ),
      http.post("/api/v1/settlements", async ({ request }) => {
        recorded = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json(
          { settlement: rentSettlement("new", 1), warnings: [] },
          { status: 201 },
        );
      }),
    );

    renderWithProviders(<SettleUpPage />, {
      routerProps: { initialEntries: [`/settle?year=${Y}&month=1`] },
    });

    await user.click(await screen.findByRole("checkbox"));

    // The viewed month is the default portion; February joins for a lump.
    expect(
      screen.getByRole("button", { name: `Jan ${Y}`, pressed: true }),
    ).toBeInTheDocument();
    await user.click(
      screen.getByRole("button", { name: `Feb ${Y}`, pressed: false }),
    );

    await user.click(
      screen.getByRole("button", { name: /Mark as settlement/ }),
    );

    await waitFor(() => {
      expect(recorded).not.toBeNull();
    });
    expect(recorded).toMatchObject({
      from_person_id: BOB_ID,
      to_person_id: ALICE_ID,
      covered_months: [
        { year: Y, month: 1 },
        { year: Y, month: 2 },
      ],
    });
  });

  it("records the transfer's own date as the paid date", async () => {
    const user = userEvent.setup();
    let settledAt = "";
    server.use(
      http.get("/api/v1/settlements/candidates", () =>
        HttpResponse.json([
          venmoLeg("t1", `${Y}-04-26`, -1375.0, BOB_ID),
          venmoLeg("t2", `${Y}-04-27`, 1375.0, ALICE_ID),
        ]),
      ),
      http.post("/api/v1/settlements", async ({ request }) => {
        ({ settled_at: settledAt } = (await request.json()) as {
          settled_at: string;
        });
        return HttpResponse.json(
          { settlement: rentSettlement("new", 1), warnings: [] },
          { status: 201 },
        );
      }),
    );

    renderWithProviders(<SettleUpPage />, {
      routerProps: { initialEntries: [`/settle?year=${Y}&month=1`] },
    });

    await user.click(await screen.findByRole("checkbox"));
    await user.click(
      screen.getByRole("button", { name: /Mark as settlement/ }),
    );

    await waitFor(() => expect(settledAt).not.toBe(""));
    // The newest leg's day, in the reader's time zone.
    expect(localISODate(new Date(settledAt))).toBe(`${Y}-04-27`);
  });

  it("covers the month the page opened on, not the oldest open month", async () => {
    // The bare URL redirects to the newest row (March) after the first render.
    const user = userEvent.setup();
    server.use(
      http.get("/api/v1/settlements/candidates", () =>
        HttpResponse.json([venmoLeg("t1", `${Y}-03-01`, -1375.0, BOB_ID)]),
      ),
    );

    renderWithProviders(<SettleUpPage />);

    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: new RegExp(`March ${Y}`) }),
      ).toHaveAttribute("aria-expanded", "true");
    });
    await user.click(await screen.findByText(/Show 1 unmatched transaction/));
    await user.click(screen.getByRole("checkbox"));

    expect(
      screen.getByRole("button", { name: `Mar ${Y}`, pressed: true }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: `Jan ${Y}`, pressed: false }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Mark as settlement for Mar/ }),
    ).toBeInTheDocument();
  });

  it("sends the legs' sender and recipient, not the outstanding direction", async () => {
    // Regression: the year balance says Bob owes Alice, but the selected
    // Venmo legs show Alice sent the money — the POST and the success copy
    // must follow the legs.
    const user = userEvent.setup();
    let recorded: Record<string, unknown> | null = null;
    server.use(
      http.get("/api/v1/settlements/candidates", () =>
        HttpResponse.json([
          {
            id: "t1",
            date: `${Y}-07-06`,
            merchant: "Venmo",
            amount: -1500.0,
            payer_person_id: ALICE_ID,
            category: "Transfers",
            score: 90,
            match_reasons: ["amount match"],
          },
          {
            id: "t2",
            date: `${Y}-07-06`,
            merchant: "Venmo",
            amount: 1500.0,
            payer_person_id: BOB_ID,
            category: "Transfers",
            score: 90,
            match_reasons: ["amount match"],
          },
        ]),
      ),
      http.post("/api/v1/settlements", async ({ request }) => {
        recorded = (await request.json()) as Record<string, unknown>;
        // The refetch then carries the new settlement, which remounts the card.
        serveSettleUp({
          ...productionResponse,
          settlements: [
            ...productionResponse.settlements,
            rentSettlement("new", 1),
          ],
        });
        return HttpResponse.json(
          { settlement: rentSettlement("new", 1), warnings: [] },
          { status: 201 },
        );
      }),
    );

    renderWithProviders(<SettleUpPage />, {
      routerProps: { initialEntries: [`/settle?year=${Y}&month=1`] },
    });

    await user.click(await screen.findByRole("checkbox"));

    await user.click(
      screen.getByRole("button", { name: /Mark as settlement/ }),
    );

    await waitFor(() => {
      expect(recorded).not.toBeNull();
    });
    expect(recorded).toMatchObject({
      from_person_id: ALICE_ID,
      to_person_id: BOB_ID,
    });
    expect(
      await screen.findByText(
        `Settlement linked — Alice paid Bob $1,500.00 for Jan ${Y}`,
      ),
    ).toBeInTheDocument();
    // The refetch landed and the message outlived it.
    await waitFor(() =>
      expect(
        within(
          screen.getByRole("table", { name: "Settlement History" }),
        ).getAllByText("$1,500.00"),
      ).toHaveLength(4),
    );
    expect(
      screen.getByText(
        `Settlement linked — Alice paid Bob $1,500.00 for Jan ${Y}`,
      ),
    ).toBeInTheDocument();
  });

  it("offers the link card first, under the hero, while the year owes", async () => {
    renderWithProviders(<SettleUpPage />);

    const link = await screen.findByRole("group", {
      name: "Link bank transactions",
    });
    const months = screen.getByRole("region", { name: "Months" });
    expect(
      link.compareDocumentPosition(months) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
  });

  it("shows the year as settled and hides link and waive actions", async () => {
    serveSettleUp(allSettledResponse);

    renderWithProviders(<SettleUpPage />);

    await waitFor(() => {
      expect(screen.getByText(`${Y} is settled`)).toBeInTheDocument();
    });

    expect(
      screen.queryByText("Link bank transactions"),
    ).not.toBeInTheDocument();
    expect(screen.queryByText("Waive Balance")).not.toBeInTheDocument();
  });

  it("renders each month's status in plain words", async () => {
    const mixed = {
      ...productionResponse,
      months: [
        makeMonth({ month: 1, balance: null, status: "settled" }),
        // February's rent payment took it past zero.
        productionResponse.months[1],
        makeMonth({
          month: 4,
          charged: aliceOwesBob(400.0),
          paid: aliceOwesBob(100.0),
          balance: aliceOwesBob(300.0),
          status: "partially_settled",
        }),
        makeMonth({
          month: 5,
          charged: aliceOwesBob(400.0),
          balance: aliceOwesBob(400.0),
          status: "carried_forward",
        }),
      ],
    };
    serveSettleUp(mixed);

    renderWithProviders(<SettleUpPage />);

    const row = async (name: string) =>
      (await screen.findByRole("button", { name: new RegExp(`${name} ${Y}`) }))
        .textContent;
    expect(await row("January")).toContain("settled Apr 26");
    expect(await row("February")).toContain("paid Apr 26");
    expect(await row("April")).toContain("partially settled");
    expect(await row("May")).toContain("unpaid");
    expect(screen.queryByText(/carried forward/)).not.toBeInTheDocument();
  });

  it("opens the month from the URL with its drill-down expanded", async () => {
    renderWithProviders(<SettleUpPage />, {
      routerProps: { initialEntries: [`/settle?year=${Y}&month=2`] },
    });

    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: new RegExp(`February ${Y}`) }),
      ).toHaveAttribute("aria-expanded", "true");
    });
    expect(screen.getByText("Lock Month")).toBeInTheDocument();
    expect(screen.getByText("Summary")).toBeInTheDocument();
  });

  it("defaults to the newest month when the current month has no activity row", async () => {
    renderWithProviders(<SettleUpPage />);

    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: new RegExp(`March ${Y}`) }),
      ).toHaveAttribute("aria-expanded", "true");
    });
    await waitFor(() => {
      expect(screen.getByText("Lock Month")).toBeInTheDocument();
    });
  });

  it("still offers lock and export for a selected month with no activity", async () => {
    renderWithProviders(<SettleUpPage />, {
      routerProps: { initialEntries: [`/settle?year=${Y}&month=6`] },
    });

    await waitFor(() => {
      expect(
        screen.getByText(new RegExp(`No settlement activity for June ${Y}`)),
      ).toBeInTheDocument();
    });
    expect(screen.getByText("Lock Month")).toBeInTheDocument();
    expect(
      screen.getByText("Export adjustments to Monarch"),
    ).toBeInTheDocument();
  });

  it("collapses the expanded month on click", async () => {
    const user = userEvent.setup();

    renderWithProviders(<SettleUpPage />, {
      routerProps: { initialEntries: [`/settle?year=${Y}&month=2`] },
    });

    await waitFor(() => {
      expect(screen.getByText("Lock Month")).toBeInTheDocument();
    });

    await user.click(
      screen.getByRole("button", { name: new RegExp(`February ${Y}`) }),
    );

    await waitFor(() => {
      expect(screen.queryByText("Lock Month")).not.toBeInTheDocument();
    });
    expect(
      screen.getByRole("button", { name: new RegExp(`February ${Y}`) }),
    ).toHaveAttribute("aria-expanded", "false");
  });

  it("shows empty state when no transactions or settlement activity exist", async () => {
    serveSettleUp(emptyResponse);

    renderWithProviders(<SettleUpPage />);

    await waitFor(() => {
      expect(
        screen.getByText(/No transactions to settle for/),
      ).toBeInTheDocument();
      expect(screen.getByText("Upload CSV")).toBeInTheDocument();
    });

    expect(screen.queryByText(/is settled$/)).not.toBeInTheDocument();
  });

  it("shows link to latest month when prior data exists", async () => {
    serveSettleUp(emptyWithPriorDataResponse);

    renderWithProviders(<SettleUpPage />);

    await waitFor(() => {
      expect(
        screen.getByText(/No transactions to settle for/),
      ).toBeInTheDocument();
      expect(screen.getByText(`View February ${Y}`)).toBeInTheDocument();
    });
  });

  it("shows upload statuses in empty state", async () => {
    serveSettleUp(emptyResponse);

    renderWithProviders(<SettleUpPage />);

    await waitFor(() => {
      expect(screen.getAllByText("not yet")).toHaveLength(2);
    });
  });
});
