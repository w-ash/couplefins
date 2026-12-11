import { HttpResponse, http } from "msw";
import { describe, expect, it } from "vitest";
import { CandidateChecklist } from "@/components/settle/CandidateChecklist";
import type { SelectedCandidate } from "@/lib/ledger";
import { ALICE_ID, BOB_ID } from "@/test/persons";
import { server } from "@/test/server";
import {
  renderWithProviders,
  screen,
  userEvent,
  waitFor,
} from "@/test/test-utils";

describe("month stepper", () => {
  it("steps forward without bound when the ceiling is unknown", async () => {
    // latest_transaction_month only covers household rows, so it can be
    // null while later-dated settlement candidates still exist — forward
    // navigation must stay available.
    server.use(
      http.get("/api/v1/settlements/candidates", () => HttpResponse.json([])),
    );

    renderWithProviders(
      <CandidateChecklist
        amount={50}
        initialSearchMonth={{ year: 2026, month: 3 }}
        searchFloor={null}
        persons={[{ id: ALICE_ID, name: "Alice" }]}
        selectedIds={[]}
        onSelectionChange={() => {}}
        latestTransactionMonth={null}
      />,
    );

    const nextButton = await screen.findByRole("button", {
      name: "Next month",
    });
    expect(nextButton).toBeEnabled();

    await userEvent.click(nextButton);
    await waitFor(() => {
      expect(screen.getByText("April 2026")).toBeInTheDocument();
    });
  });
});

describe("transfers", () => {
  const legs = [
    {
      id: "c1",
      date: "2026-03-04",
      merchant: "Venmo",
      amount: -50,
      payer_person_id: ALICE_ID,
      match_reasons: ["exact amount"],
    },
    {
      id: "c2",
      date: "2026-03-04",
      merchant: "Venmo",
      amount: 50,
      payer_person_id: BOB_ID,
      match_reasons: ["exact amount"],
    },
  ];

  function renderChecklist(
    onSelectionChange: (selected: SelectedCandidate[]) => void = () => {},
  ) {
    server.use(
      http.get("/api/v1/settlements/candidates", () => HttpResponse.json(legs)),
    );
    renderWithProviders(
      <CandidateChecklist
        amount={50}
        initialSearchMonth={{ year: 2026, month: 3 }}
        searchFloor={null}
        persons={[
          { id: ALICE_ID, name: "Alice" },
          { id: BOB_ID, name: "Bob" },
        ]}
        selectedIds={[]}
        onSelectionChange={onSelectionChange}
        latestTransactionMonth={null}
      />,
    );
  }

  it("lists a transfer's two legs as one row, open from the start", async () => {
    renderChecklist();

    const toggle = await screen.findByRole("button", {
      name: "1 matching transfer",
    });
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(await screen.findAllByRole("checkbox")).toHaveLength(1);
    expect(screen.getByText("Mar 4 · Alice → Bob")).toBeInTheDocument();
  });

  it("picks both legs with one tick", async () => {
    const picked: string[][] = [];
    renderChecklist((selected) => picked.push(selected.map((c) => c.id)));

    await userEvent.setup().click(await screen.findByRole("checkbox"));
    expect(picked).toEqual([["c1", "c2"]]);
  });

  it("closes and opens on the summary", async () => {
    const user = userEvent.setup();
    renderChecklist();

    const toggle = await screen.findByRole("button", {
      name: "1 matching transfer",
    });
    await screen.findByRole("checkbox");
    await user.click(toggle);
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
    await user.click(toggle);
    expect(screen.getByRole("checkbox")).toBeInTheDocument();
  });
});
