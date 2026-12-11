import type {
  ActivityKind,
  ContributionKind,
  DashboardPersonResponse,
  LoanKind,
  ObligationKind,
  ObligationStatus,
  OwnerAmountResponse,
} from "@/api/generated/model";

/** The account name a hand-entered contribution goes to unless changed. */
export const DEFAULT_MANUAL_ACCOUNT = "Escrow";

/** The summary line of a native disclosure in a house section. */
export const detailsSummaryClass =
  "cursor-pointer text-sm font-medium text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";

/** A table column a phone leaves out, so the amounts keep their room. */
export const wideOnlyClass = "hidden sm:table-cell";

/** One owner of the house, as the House response names them. */
export type Owner = DashboardPersonResponse;

export const CONTRIBUTION_KIND_LABELS: Record<ContributionKind, string> = {
  closing: "Closing",
  "loan-interest": "Loan interest",
  "loan-principal": "Loan principal",
  "property-tax": "Property tax",
  insurance: "Insurance",
  repair: "Repairs",
  "agreed-work": "Agreed work",
};

/** Labels for a manual entry's share kind, which may also be "none". */
export const SHARE_KIND_LABELS: Record<ContributionKind | "none", string> = {
  ...CONTRIBUTION_KIND_LABELS,
  none: "None",
};

export const LOAN_KIND_LABELS: Record<LoanKind, string> = {
  interest_only: "Interest only",
  amortizing: "Amortizing",
};

export const OBLIGATION_KIND_LABELS: Record<ObligationKind, string> = {
  loan_payment: "Loan payment",
  property_tax: "Property tax",
  insurance: "Insurance",
  other: "Other",
};

export const ACTIVITY_KIND_LABELS: Record<ActivityKind, string> = {
  deposit: "Deposit",
  payment: "Payment",
  refund: "Refund",
  transfer: "Transfer",
};

/** Looks up one owner's entry in a per-owner list served in persons order. */
export function forOwner<T extends { person_id: string }>(
  list: T[],
  personId: string,
): T | undefined {
  return list.find((entry) => entry.person_id === personId);
}

/** One owner's amount in a per-owner list, 0 when the list has no entry. */
export function ownerAmount(
  list: OwnerAmountResponse[],
  personId: string,
): number {
  return forOwner(list, personId)?.amount ?? 0;
}

export const OBLIGATION_STATUS_LABELS: Record<ObligationStatus, string> = {
  due: "Due",
  late: "Late",
  paid: "Paid",
};
