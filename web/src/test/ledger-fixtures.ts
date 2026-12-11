import type {
  LedgerMonthResponse,
  LedgerSettlementResponse,
  PayerSplitSummaryResponse,
  SettleUpDataResponse,
} from "@/api/generated/model";
import { ALICE_ID, BOB_ID, PERSONS } from "@/test/persons";

// Shared ledger fixture skeletons for the Settle Up suites. Each suite wraps
// these with its own scenario defaults (viewed month, amounts).

export function makeLedgerMonth(
  overrides: Partial<LedgerMonthResponse> &
    Pick<LedgerMonthResponse, "year" | "month">,
): LedgerMonthResponse {
  return {
    charged: null,
    paid: null,
    balance: null,
    status: "settled",
    runs_against_year: false,
    ...overrides,
  };
}

export function makeLedgerSettlement(
  overrides: Partial<LedgerSettlementResponse> &
    Pick<LedgerSettlementResponse, "id" | "from_person_id" | "to_person_id">,
): LedgerSettlementResponse {
  return {
    amount: 0,
    method: null,
    is_waived: false,
    notes: "",
    settled_at: "",
    created_at: "",
    linked_transaction_ids: [],
    linked_transactions: [],
    portions: [],
    ...overrides,
  };
}

export function makePayerSplit(
  overrides: Partial<PayerSplitSummaryResponse> = {},
): PayerSplitSummaryResponse {
  return {
    payer_person_id: ALICE_ID,
    fronted: 0,
    their_share: 0,
    partner_share: 0,
    transaction_count: 0,
    ...overrides,
  };
}

/** A Settle Up response for Alice and Bob, with one empty split per payer. */
export function makeSettleUpData(
  overrides: Partial<SettleUpDataResponse> &
    Pick<SettleUpDataResponse, "year" | "month">,
): SettleUpDataResponse {
  const splits = overrides.payer_splits ?? [
    makePayerSplit({ payer_person_id: ALICE_ID }),
    makePayerSplit({ payer_person_id: BOB_ID }),
  ];
  return {
    years: [],
    months: [],
    settlements: [],
    upload_statuses: [],
    persons: PERSONS.map(({ id, name }) => ({ id, name })),
    is_finalized: false,
    finalized_at: null,
    transaction_count: splits.reduce((s, p) => s + p.transaction_count, 0),
    latest_transaction_month: null,
    finalization_warnings: [],
    payer_splits: splits,
    payer_group_splits: [],
    ...overrides,
  };
}
