import type { ActivityRowResponse } from "@/api/generated/model";
import { PersonBadge } from "@/components/PersonBadge";
import { Pill } from "@/components/Pill";
import { Section, SectionEmpty } from "@/components/Section";
import { cn } from "@/lib/cn";
import {
  amountColorClass,
  dotted,
  formatCurrency,
  formatDate,
  formatSignedCurrency,
} from "@/lib/format";
import { ACTIVITY_KIND_LABELS, type Owner, ownerAmount } from "@/lib/house";
import {
  amountCellClass,
  amountHeaderCellClass,
  cellClass,
  headerCellClass,
  phoneNoteClass,
  tableHeaderRowClass,
  wideOnlyClass,
} from "@/lib/layout";
import { usePersonMaps } from "@/lib/persons";

export function RecentActivitySection({
  activity,
  owners,
  example,
}: {
  example: boolean;
  activity: ActivityRowResponse[];
  owners: Owner[];
}) {
  const { getPersonName, getPersonColor } = usePersonMaps(owners);
  const sharesText = (row: ActivityRowResponse) =>
    owners
      .map((o) => `${o.name} ${formatCurrency(ownerAmount(row.shares, o.id))}`)
      .join(" · ");

  return (
    <Section
      example={example}
      id="house-activity"
      title="Recent activity"
      description="The latest movement on the joint accounts."
    >
      {activity.length === 0 ? (
        <SectionEmpty>No activity yet.</SectionEmpty>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className={tableHeaderRowClass}>
                <th scope="col" className={headerCellClass}>
                  Date
                </th>
                <th scope="col" className={headerCellClass}>
                  Who
                </th>
                <th scope="col" className={cn(headerCellClass, wideOnlyClass)}>
                  Kind
                </th>
                <th scope="col" className={cn(headerCellClass, wideOnlyClass)}>
                  Budget line
                </th>
                <th scope="col" className={amountHeaderCellClass}>
                  Amount
                </th>
              </tr>
            </thead>
            <tbody>
              {activity.map((row) => (
                <tr
                  key={row.id}
                  className="border-b border-border-muted align-top"
                >
                  <td className={cn(cellClass, "whitespace-nowrap")}>
                    {formatDate(row.date)}
                    <p className="mt-0.5 text-xs text-muted-foreground">
                      {row.account_name}
                    </p>
                  </td>
                  <td className={cellClass}>
                    {row.person_id ? (
                      <PersonBadge
                        name={getPersonName(row.person_id)}
                        accentColor={getPersonColor(row.person_id)}
                        size="xs"
                      />
                    ) : (
                      "—"
                    )}
                    <p className={phoneNoteClass}>
                      {dotted(ACTIVITY_KIND_LABELS[row.kind], row.budget_line)}
                    </p>
                  </td>
                  <td className={cn(cellClass, wideOnlyClass)}>
                    <Pill>{ACTIVITY_KIND_LABELS[row.kind]}</Pill>
                  </td>
                  <td className={cn(cellClass, wideOnlyClass)}>
                    {row.budget_line ?? "—"}
                  </td>
                  <td
                    className={cn(
                      amountCellClass,
                      amountColorClass(row.amount),
                    )}
                  >
                    {formatSignedCurrency(row.amount)}
                    <p className="mt-0.5 text-xs text-muted-foreground">
                      {sharesText(row)}
                    </p>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Section>
  );
}
