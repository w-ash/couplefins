import type {
  AdvanceEntryResponse,
  AdvancesSectionResponse,
  OwnerAdvancesResponse,
} from "@/api/generated/model";
import { Banner } from "@/components/Banner";
import {
  type AmountColumn,
  OwnerAmountsTable,
} from "@/components/house/OwnerAmountsTable";
import { Section, SectionList } from "@/components/Section";
import { dotted, formatDate, formatSignedCurrency, plural } from "@/lib/format";
import { detailsSummaryClass, forOwner, type Owner } from "@/lib/house";

const COLUMNS: AmountColumn<OwnerAdvancesResponse>[] = [
  { label: "Paid", value: (a) => a.advanced },
  { label: "Paid back", value: (a) => a.repaid },
  { label: "Still owed", value: (a) => a.owed, className: "font-medium" },
];

function EntryList({ entries }: { entries: AdvanceEntryResponse[] }) {
  return (
    <SectionList className="mt-2 text-sm">
      {entries.map((e) => (
        <li key={e.id} className="flex justify-between gap-4 py-2">
          <span className="min-w-0">
            {e.merchant}
            <span className="block text-xs opacity-80">
              {dotted(formatDate(e.date), e.account_name, e.notes || null)}
            </span>
          </span>
          <span className="shrink-0 tabular-nums">
            {formatSignedCurrency(e.amount)}
          </span>
        </li>
      ))}
    </SectionList>
  );
}

/** What the joint account owes each owner for purchases tagged `joint` on their own accounts, and the rows behind it. */
export function AdvancesSection({
  advances,
  owners,
  example,
}: {
  example: boolean;
  advances: AdvancesSectionResponse;
  owners: Owner[];
}) {
  return (
    <Section
      example={example}
      id="house-advances"
      title="The joint account owes"
      description="Purchases each of you paid for that the joint account should cover, less what it has paid back. Below zero, it paid back too much, or a purchase is missing."
    >
      <OwnerAmountsTable
        columns={COLUMNS}
        entries={advances.owners}
        owners={owners}
      />
      {owners.map((o) => {
        const entries = forOwner(advances.owners, o.id)?.entries ?? [];
        return (
          entries.length > 0 && (
            <details key={o.id} className="mt-3">
              <summary className={detailsSummaryClass}>
                {o.name}: {plural("row", entries.length)}
              </summary>
              <EntryList entries={entries} />
            </details>
          )
        );
      })}
      {advances.unattributed.length > 0 && (
        <Banner
          tone="warning"
          role="status"
          className="mt-4"
          title={`${plural("joint payment", advances.unattributed.length)} to label`}
        >
          <p>
            If one pays a person back, give it one <code>repays:</code> label
            with their name, in its tags on the Transactions page. Until then,
            that person still looks owed. If it pays no one back, a label such
            as <code>pot:bills</code> says what it is for.
          </p>
          <EntryList entries={advances.unattributed} />
        </Banner>
      )}
    </Section>
  );
}
