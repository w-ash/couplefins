import type { OwnerAdvancesResponse } from "@/api/generated/model";
import {
  type AmountColumn,
  OwnerAmountsTable,
} from "@/components/house/OwnerAmountsTable";
import { Section } from "@/components/Section";
import type { Owner } from "@/lib/house";

const COLUMNS: AmountColumn<OwnerAdvancesResponse>[] = [
  { label: "Paid", value: (a) => a.advanced },
  { label: "Paid back", value: (a) => a.repaid },
  { label: "Still owed", value: (a) => a.owed, className: "font-medium" },
];

/** What the joint account owes each owner for purchases tagged `joint` on their own accounts. */
export function AdvancesSection({
  advances,
  owners,
  example,
}: {
  example: boolean;
  advances: OwnerAdvancesResponse[];
  owners: Owner[];
}) {
  return (
    <Section
      example={example}
      id="house-advances"
      title="The joint account owes"
      description="Purchases each of you paid for that the joint account should cover, less what it has paid back. Below zero, it paid back too much."
    >
      <OwnerAmountsTable columns={COLUMNS} entries={advances} owners={owners} />
    </Section>
  );
}
