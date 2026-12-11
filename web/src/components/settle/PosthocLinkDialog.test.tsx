import { HttpResponse, http } from "msw";
import { describe, expect, it } from "vitest";
import type {
  MarkTransactionRequest,
  SettlementCandidateResponse,
} from "@/api/generated/model";
import { usePersonMaps } from "@/lib/persons";
import { makeLedgerSettlement } from "@/test/ledger-fixtures";
import { ALICE_ID, BOB_ID, PERSONS } from "@/test/persons";
import { server } from "@/test/server";
import {
  renderWithProviders,
  screen,
  userEvent,
  waitFor,
} from "@/test/test-utils";
import { PosthocLinkDialog } from "./PosthocLinkDialog";

const SETTLEMENT = makeLedgerSettlement({
  id: "s1",
  amount: 50,
  from_person_id: ALICE_ID,
  to_person_id: BOB_ID,
  portions: [{ year: 2026, month: 3, amount: 50 }],
  linked_transactions: [
    {
      id: "t-linked",
      date: "2026-03-02",
      merchant: "Zelle",
      amount: -50,
      payer_person_id: ALICE_ID,
    },
  ],
});

// A sent and a received leg of the same transfer, so both list as a pair.
const CANDIDATES: SettlementCandidateResponse[] = [
  {
    id: "t-venmo",
    date: "2026-03-04",
    merchant: "Venmo",
    amount: -50,
    payer_person_id: ALICE_ID,
    category: "Transfer",
    score: 1,
    match_reasons: ["exact amount"],
  },
  {
    id: "t-venmo-in",
    date: "2026-03-04",
    merchant: "Venmo",
    amount: 50,
    payer_person_id: BOB_ID,
    category: "Transfer",
    score: 1,
    match_reasons: ["exact amount"],
  },
];

function Harness() {
  const people = usePersonMaps(PERSONS);
  return (
    <PosthocLinkDialog
      onClose={() => {}}
      settlement={SETTLEMENT}
      persons={PERSONS}
      people={people}
      latestTransactionMonth={{ year: 2026, month: 3 }}
    />
  );
}

function renderDialog() {
  server.use(
    http.get("/api/v1/settlements/candidates", () =>
      HttpResponse.json(CANDIDATES),
    ),
  );
  renderWithProviders(<Harness />);
}

describe("PosthocLinkDialog", () => {
  it("names the payment and lists what is already linked", async () => {
    renderDialog();
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent(/Alice\s*paid\s*Bob\s*\$50\.00/);
    expect(
      screen.getByRole("button", { name: "Unlink Zelle" }),
    ).toBeInTheDocument();
  });

  it("unlinks a linked transaction", async () => {
    let unlinked = "";
    server.use(
      http.delete(
        "/api/v1/settlements/:settlementId/links/:transactionId",
        ({ params }) => {
          unlinked = `${params.settlementId}/${params.transactionId}`;
          return new HttpResponse(null, { status: 204 });
        },
      ),
    );
    renderDialog();
    await userEvent
      .setup()
      .click(await screen.findByRole("button", { name: "Unlink Zelle" }));
    await waitFor(() => expect(unlinked).toBe("s1/t-linked"));
  });

  it("shows why an unlink failed", async () => {
    server.use(
      http.delete(
        "/api/v1/settlements/:settlementId/links/:transactionId",
        () =>
          HttpResponse.json(
            { error: { code: "LOCKED", message: "The month is locked." } },
            { status: 409 },
          ),
      ),
    );
    renderDialog();
    await userEvent
      .setup()
      .click(await screen.findByRole("button", { name: "Unlink Zelle" }));
    expect(await screen.findByText("The month is locked.")).toBeInTheDocument();
  });

  it("links a picked candidate to the payment", async () => {
    const bodies: MarkTransactionRequest[] = [];
    server.use(
      http.post("/api/v1/settlements/mark-transaction", async ({ request }) => {
        bodies.push((await request.json()) as MarkTransactionRequest);
        return HttpResponse.json({});
      }),
    );
    renderDialog();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("checkbox"));
    await user.click(
      screen.getByRole("button", { name: "Link 2 transactions" }),
    );
    // A landed link clears the pick.
    await waitFor(() =>
      expect(
        screen.queryByRole("button", { name: "Link 2 transactions" }),
      ).not.toBeInTheDocument(),
    );
    expect(bodies).toEqual([
      { transaction_id: "t-venmo", settlement_id: "s1", is_settlement: true },
      {
        transaction_id: "t-venmo-in",
        settlement_id: "s1",
        is_settlement: true,
      },
    ]);
  });

  it("shows the server's message when linking fails", async () => {
    server.use(
      http.post("/api/v1/settlements/mark-transaction", () =>
        HttpResponse.json(
          { error: { code: "CONFLICT", message: "Already linked elsewhere." } },
          { status: 409 },
        ),
      ),
    );
    renderDialog();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("checkbox"));
    await user.click(
      screen.getByRole("button", { name: "Link 2 transactions" }),
    );
    expect(
      await screen.findByText("Already linked elsewhere."),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Link 2 transactions" }),
    ).toBeInTheDocument();
  });
});
