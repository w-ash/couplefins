import type { PutInSectionResponse } from "@/api/generated/model";
import { Section } from "@/components/Section";
import { StatsGrid } from "@/components/StatsGrid";
import { cn } from "@/lib/cn";
import { formatCurrency } from "@/lib/format";
import { CONTRIBUTION_KIND_LABELS, type Owner, ownerAmount } from "@/lib/house";
import {
  amountCellClass,
  amountHeaderCellClass,
  cellClass,
  headerCellClass,
  phoneNoteClass,
  tableHeaderRowClass,
  wideOnlyClass,
} from "@/lib/layout";

export function PutInSection({
  putIn,
  owners,
  example,
}: {
  example: boolean;
  putIn: PutInSectionResponse;
  owners: Owner[];
}) {
  return (
    <Section
      example={example}
      id="house-put-in"
      title="Put in"
      description="What each owner has put into the house to date."
    >
      <StatsGrid
        stats={[
          ...owners.map((o) => ({
            label: o.name,
            value: formatCurrency(ownerAmount(putIn.totals, o.id)),
          })),
          { label: "Together", value: formatCurrency(putIn.total) },
        ]}
      />
      <div className="mt-4 overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className={tableHeaderRowClass}>
              <th scope="col" className={headerCellClass}>
                Kind
              </th>
              {owners.map((o) => (
                <th key={o.id} scope="col" className={amountHeaderCellClass}>
                  {o.name}
                </th>
              ))}
              <th
                scope="col"
                className={cn(amountHeaderCellClass, wideOnlyClass)}
              >
                Total
              </th>
            </tr>
          </thead>
          <tbody>
            {putIn.kinds.map((row) => (
              <tr key={row.kind} className="border-b border-border-muted">
                <td className={cellClass}>
                  {CONTRIBUTION_KIND_LABELS[row.kind]}
                  <p className={phoneNoteClass}>
                    Total {formatCurrency(row.total)}
                  </p>
                </td>
                {owners.map((o) => (
                  <td key={o.id} className={amountCellClass}>
                    {formatCurrency(ownerAmount(row.amounts, o.id))}
                  </td>
                ))}
                <td
                  className={cn(amountCellClass, "font-medium", wideOnlyClass)}
                >
                  {formatCurrency(row.total)}
                </td>
              </tr>
            ))}
            <tr className="text-muted-foreground">
              <td className={cellClass}>Deposits not yet spent</td>
              {owners.map((o) => (
                <td key={o.id} className={amountCellClass}>
                  {formatCurrency(ownerAmount(putIn.unspent_deposits, o.id))}
                </td>
              ))}
              <td className={cn(cellClass, wideOnlyClass)} />
            </tr>
          </tbody>
        </table>
      </div>
    </Section>
  );
}
