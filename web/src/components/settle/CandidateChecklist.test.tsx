import { HttpResponse, http } from "msw";
import { describe, expect, it } from "vitest";
import { CandidateChecklist } from "@/components/settle/CandidateChecklist";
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

describe("disclosure", () => {
  const matches = [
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

  function renderChecklist(defaultExpanded: boolean) {
    server.use(
      http.get("/api/v1/settlements/candidates", () =>
        HttpResponse.json(matches),
      ),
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
        onSelectionChange={() => {}}
        latestTransactionMonth={null}
        defaultExpanded={defaultExpanded}
      />,
    );
  }

  it("hides the candidates behind a summary when collapsed", async () => {
    renderChecklist(false);

    const toggle = await screen.findByRole("button", {
      name: "2 matching transfers",
    });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
    expect(screen.queryByText("March 2026")).not.toBeInTheDocument();
  });

  it("opens and closes on the summary", async () => {
    const user = userEvent.setup();
    renderChecklist(false);

    await user.click(
      await screen.findByRole("button", { name: "2 matching transfers" }),
    );
    expect(screen.getAllByRole("checkbox")).toHaveLength(2);
    expect(screen.getByText("March 2026")).toBeInTheDocument();

    await user.click(
      screen.getByRole("button", { name: "2 matching transfers" }),
    );
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
  });

  it("starts open when the caller asks for it", async () => {
    renderChecklist(true);

    await waitFor(() => {
      expect(screen.getAllByRole("checkbox")).toHaveLength(2);
    });
    expect(
      screen.getByRole("button", { name: "2 matching transfers" }),
    ).toHaveAttribute("aria-expanded", "true");
  });
});
