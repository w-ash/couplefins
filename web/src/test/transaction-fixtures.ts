import type { TransactionResponse } from "@/api/generated/model";
import { ALICE_ID, BOB_ID } from "@/test/persons";

export function makeTx(
  overrides: Partial<TransactionResponse> = {},
): TransactionResponse {
  const tx: TransactionResponse = {
    id: "tx",
    date: "2026-01-15",
    merchant: "Generic Merchant",
    category: "Generic",
    account: "Chase",
    amount: -50,
    notes: "",
    tags: [],
    payer_person_id: ALICE_ID,
    payer_percentage: 50,
    household: true,
    is_excluded: false,
    is_settlement: false,
    is_transfer: false,
    is_income: false,
    original_date: null,
    original_amount: null,
    is_joint: false,
    is_advance: false,
    shares: {},
    share_amounts: {},
    owner_shares: null,
    depositor_person_id: null,
    ...overrides,
  };
  // Mirror the server: per-person shares follow the payer split unless a
  // test pins them.
  if (!overrides.shares && tx.payer_person_id) {
    const other = tx.payer_person_id === ALICE_ID ? BOB_ID : ALICE_ID;
    tx.shares = {
      [tx.payer_person_id]: tx.payer_percentage,
      [other]: 100 - tx.payer_percentage,
    };
  }
  // Mirror the server: the first owner (the payer of a personal row, Alice of a
  // joint row) takes the half-up cent; the other takes the remainder.
  if (!overrides.share_amounts) {
    const ids = Object.keys(tx.shares);
    const first =
      tx.is_joint || !tx.payer_person_id ? ids[0] : tx.payer_person_id;
    const second = ids.find((id) => id !== first);
    if (first && second) {
      const cents = Math.round(Math.abs(tx.amount) * 100);
      const firstCents = Math.floor(
        (cents * (tx.shares[first] ?? 0) + 50) / 100,
      );
      tx.share_amounts = {
        [first]: firstCents / 100,
        [second]: (cents - firstCents) / 100,
      };
    }
  }
  return tx;
}
