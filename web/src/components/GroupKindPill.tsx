import type { GroupKind } from "@/api/generated/model";
import { Pill } from "@/components/Pill";

/** A group kind that is not spending, and the caption Budget shows for it. */
type NonSpendingKind = Exclude<GroupKind, "expense">;

export const NON_SPENDING_CAPTION =
  "Excluded from spending, budgets, and settlement";

const LABELS: Record<NonSpendingKind, { label: string; title: string }> = {
  transfer: {
    label: "Transfer",
    title: `Transfer — money movement, not spending. ${NON_SPENDING_CAPTION}.`,
  },
  income: {
    label: "Income",
    title: `Income — money in, not spending. ${NON_SPENDING_CAPTION}.`,
  },
};

/** Marks a transfer- or income-kind group, or one of its rows. */
export function GroupKindPill({ kind }: { kind: NonSpendingKind }) {
  const { label, title } = LABELS[kind];
  return <Pill title={title}>{label}</Pill>;
}

/** Marks a row from a joint account: no payer, shares by owner. */
export function JointPill() {
  return (
    <Pill title="Joint account — outside settlement; shares by owner">
      Joint
    </Pill>
  );
}

/** Marks an account whose rows were all entered by hand on the Ownership page. */
export function HandEnteredPill() {
  return (
    <Pill title="Hand-entered on the Ownership page — never marked joint or unmarked">
      Hand-entered
    </Pill>
  );
}
