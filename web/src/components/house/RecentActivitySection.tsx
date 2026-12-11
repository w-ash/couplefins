import type { ActivityRowResponse } from "@/api/generated/model";
import { PersonBadge } from "@/components/PersonBadge";
import { Section, SectionEmpty } from "@/components/Section";
import { cn } from "@/lib/cn";
import {
  amountColorClass,
  formatCurrency,
  formatDate,
  formatSignedCurrency,
} from "@/lib/format";
import { type Owner, ownerAmount } from "@/lib/house";
import {
  amountCellClass,
  amountHeaderCellClass,
  cellClass,
  headerCellClass,
  tableHeaderRowClass,
} from "@/lib/layout";
import { ActivityKindPill } from "./ActivityKindPill";

export function RecentActivitySection({
  activity,
  owners,
  getPersonName,
  getPersonColor,
  example = false,
}: {
  example?: boolean;
  activity: ActivityRowResponse[];
  owners: Owner[];
  getPersonName: (id: string) => string;
  getPersonColor: (id: string) => string;
}) {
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
                <th scope="col" className={headerCellClass}>
                  Kind
                </th>
                <th scope="col" className={headerCellClass}>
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
                  className="border-b border-border/60 align-top"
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
                  </td>
                  <td className={cellClass}>
                    <ActivityKindPill kind={row.kind} />
                  </td>
                  <td className={cellClass}>{row.budget_line ?? "—"}</td>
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
