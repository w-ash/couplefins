import { describe, expect, it } from "vitest";
import type {
  LedgerMonthResponse,
  LedgerYearResponse,
} from "@/api/generated/model";
import { makeLedgerMonth } from "@/test/ledger-fixtures";
import { ALICE_ID, BOB_ID } from "@/test/persons";
import {
  computeSettlementAmount,
  defaultLedgerYear,
  deriveSettlementDirection,
  formatPortionPeriod,
  ledgerYears,
  monthPaidState,
  pairTransfers,
  type SelectedCandidate,
} from "./ledger";

const Y = new Date().getFullYear();

function makeYear(overrides: Partial<LedgerYearResponse>): LedgerYearResponse {
  return {
    year: Y,
    charged: null,
    paid: null,
    balance: null,
    span: null,
    ...overrides,
  };
}

const owed = (amount: number) => ({
  amount,
  from_person_id: BOB_ID,
  to_person_id: ALICE_ID,
});

describe("ledgerYears", () => {
  it("lists the served years oldest first", () => {
    // The API pads the list with the current year itself.
    expect(
      ledgerYears([
        makeYear({ year: Y }),
        makeYear({ year: Y - 1, charged: owed(100) }),
        makeYear({ year: Y - 2, charged: owed(50) }),
      ]),
    ).toEqual([Y - 2, Y - 1, Y]);
  });

  it("offers the current year even with no data at all", () => {
    expect(ledgerYears([])).toEqual([Y]);
  });
});

describe("defaultLedgerYear", () => {
  it("opens on the current year when it has activity", () => {
    expect(
      defaultLedgerYear([
        makeYear({ year: Y - 1, balance: owed(80) }),
        makeYear({ year: Y, charged: owed(100), balance: owed(100) }),
      ]),
    ).toBe(Y);
  });

  it("falls back to the oldest year still carrying a balance when the current year is empty", () => {
    // The January case: no rows for this year yet, last year still owes.
    expect(
      defaultLedgerYear([
        makeYear({ year: Y - 2, charged: owed(50), balance: owed(50) }),
        makeYear({ year: Y - 1, charged: owed(80), balance: owed(80) }),
        makeYear({ year: Y }),
      ]),
    ).toBe(Y - 2);
  });

  it("falls back to the newest year with activity when everything is settled", () => {
    expect(
      defaultLedgerYear([
        makeYear({ year: Y - 2, charged: owed(50) }),
        makeYear({ year: Y - 1, charged: owed(80), paid: owed(80) }),
        makeYear({ year: Y }),
      ]),
    ).toBe(Y - 1);
  });

  it("defaults to the current year when there is no data", () => {
    expect(defaultLedgerYear([])).toBe(Y);
  });
});

describe("formatPortionPeriod", () => {
  const p = (month: number, year = Y, amount = 100) => ({
    year,
    month,
    amount,
  });

  it("names a single covered month in full", () => {
    expect(formatPortionPeriod([p(1)], Y)).toBe("January");
  });

  it("collapses three or more consecutive months to a span", () => {
    expect(formatPortionPeriod([p(1), p(2), p(3)], Y)).toBe("Jan – Mar");
  });

  it("collapses a whole waived year to one span", () => {
    const all = Array.from({ length: 12 }, (_, i) => p(i + 1));
    expect(formatPortionPeriod(all, Y)).toBe("Jan – Dec");
  });

  it("lists two consecutive months rather than spanning them", () => {
    expect(formatPortionPeriod([p(1), p(2)], Y)).toBe("Jan, Feb");
  });

  it("caps a scattered set at three months and counts the rest", () => {
    expect(formatPortionPeriod([p(1), p(3), p(5), p(7), p(9)], Y)).toBe(
      "Jan, Mar, May +2",
    );
  });

  it("carries the year for a month outside the year being viewed", () => {
    expect(formatPortionPeriod([p(12, Y - 1)], Y)).toBe(`Dec ${Y - 1}`);
  });

  it("spans a year boundary", () => {
    expect(formatPortionPeriod([p(11, Y - 1), p(12, Y - 1), p(1)], Y)).toBe(
      `Nov ${Y - 1} – Jan`,
    );
  });

  it("orders portions the API sent out of sequence", () => {
    expect(formatPortionPeriod([p(3), p(1), p(2)], Y)).toBe("Jan – Mar");
  });

  it("ignores the sign — a negative portion still covers its month", () => {
    expect(formatPortionPeriod([p(1, Y, 900), p(2, Y, -100)], Y)).toBe(
      "Jan, Feb",
    );
  });

  it("falls back to a dash when nothing was recorded", () => {
    expect(formatPortionPeriod([], Y)).toBe("—");
  });
});

function candidate(overrides: Partial<SelectedCandidate>): SelectedCandidate {
  return {
    id: "1",
    date: "2026-03-04",
    amount: -50,
    merchant: "Venmo",
    payer_person_id: ALICE_ID,
    ...overrides,
  };
}

describe("computeSettlementAmount", () => {
  it("returns 0 for no selection", () => {
    expect(computeSettlementAmount([])).toBe(0);
  });

  it("sums two same-sign transfers to exact cents (no float dust)", () => {
    // 10.12 + 10.25 float-sums to 20.369999999999997
    const selected = [
      candidate({ id: "1", amount: -10.12 }),
      candidate({ id: "2", amount: -10.25 }),
    ];
    expect(computeSettlementAmount(selected)).toBe(20.37);
  });

  it("takes the larger side of a debit/credit pair", () => {
    const selected = [
      candidate({ id: "1", amount: -95.5 }),
      candidate({ id: "2", amount: 95.5, payer_person_id: BOB_ID }),
    ];
    expect(computeSettlementAmount(selected)).toBe(95.5);
  });
});

describe("deriveSettlementDirection", () => {
  const persons = [{ id: ALICE_ID }, { id: BOB_ID }];

  it("reads sender and recipient from a debit/credit pair", () => {
    const selected = [
      candidate({ id: "1", amount: -95.5, payer_person_id: ALICE_ID }),
      candidate({ id: "2", amount: 95.5, payer_person_id: BOB_ID }),
    ];
    expect(deriveSettlementDirection(selected, persons)).toEqual({
      from_person_id: ALICE_ID,
      to_person_id: BOB_ID,
    });
  });

  it("fills the missing side of a single leg with the other person", () => {
    expect(
      deriveSettlementDirection(
        [candidate({ amount: -50, payer_person_id: BOB_ID })],
        persons,
      ),
    ).toEqual({ from_person_id: BOB_ID, to_person_id: ALICE_ID });
    expect(
      deriveSettlementDirection(
        [candidate({ amount: 50, payer_person_id: BOB_ID })],
        persons,
      ),
    ).toEqual({ from_person_id: ALICE_ID, to_person_id: BOB_ID });
  });

  it("returns null for contradictory or empty selections", () => {
    // Two senders.
    expect(
      deriveSettlementDirection(
        [
          candidate({ id: "1", amount: -50, payer_person_id: ALICE_ID }),
          candidate({ id: "2", amount: -50, payer_person_id: BOB_ID }),
        ],
        persons,
      ),
    ).toBeNull();
    // Same person on both sides.
    expect(
      deriveSettlementDirection(
        [
          candidate({ id: "1", amount: -50, payer_person_id: ALICE_ID }),
          candidate({ id: "2", amount: 50, payer_person_id: ALICE_ID }),
        ],
        persons,
      ),
    ).toBeNull();
    expect(deriveSettlementDirection([], persons)).toBeNull();
  });
});

describe("pairTransfers", () => {
  const leg = (id: string, date: string, amount: number, payer: string) =>
    candidate({ id, date, amount, payer_person_id: payer });

  it("pairs a sent and a received leg of one transfer, nearest date first", () => {
    const sent = leg("s", "2026-10-01", -1500, ALICE_ID);
    const received = leg("r", "2026-10-02", 1500, BOB_ID);
    const later = leg("r2", "2026-11-01", 1500, BOB_ID);
    expect(pairTransfers([later, received, sent])).toEqual({
      pairs: [[sent, received]],
      singles: [[later]],
    });
  });

  it("leaves same-sign or same-person legs single", () => {
    const a = leg("a", "2026-10-01", -50, ALICE_ID);
    const b = leg("b", "2026-10-01", -50, BOB_ID);
    const c = leg("c", "2026-10-01", 50, ALICE_ID);
    expect(pairTransfers([a, b]).pairs).toEqual([]);
    expect(pairTransfers([a, c]).pairs).toEqual([]);
  });
});

describe("monthPaidState", () => {
  const month = (overrides: Partial<LedgerMonthResponse>) =>
    makeLedgerMonth({ year: Y, month: 1, ...overrides });
  const aliceOwes = (amount: number) => ({
    amount,
    from_person_id: ALICE_ID,
    to_person_id: BOB_ID,
  });

  it("names a month with no payment unpaid, never carried forward", () => {
    expect(
      monthPaidState(
        month({
          charged: aliceOwes(80),
          balance: aliceOwes(80),
          status: "carried_forward",
        }),
      ),
    ).toBe("unpaid");
  });

  it("tells a month paid short from one paid past zero", () => {
    const partial = month({
      charged: aliceOwes(400),
      paid: aliceOwes(100),
      balance: aliceOwes(300),
      status: "partially_settled",
    });
    const overpaid = month({
      charged: aliceOwes(300),
      paid: aliceOwes(1500),
      balance: owed(1200),
      status: "partially_settled",
    });
    expect(monthPaidState(partial)).toBe("partial");
    expect(monthPaidState(overpaid)).toBe("paid");
  });

  it("keeps settled", () => {
    expect(monthPaidState(month({ status: "settled" }))).toBe("settled");
  });
});
