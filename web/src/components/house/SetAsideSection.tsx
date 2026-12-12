import type { ReactNode } from "react";
import type {
  OwnerDepositsResponse,
  SetAsideSectionResponse,
} from "@/api/generated/model";
import { Section, SectionEmpty } from "@/components/Section";
import { cn } from "@/lib/cn";
import {
  amountColorClass,
  dotted,
  formatCurrency,
  formatDate,
  formatSignedCurrency,
} from "@/lib/format";
import { forOwner, type Owner } from "@/lib/house";
import {
  amountCellClass,
  amountHeaderCellClass,
  cellClass,
  headerCellClass,
  phoneNoteClass,
  tableHeaderRowClass,
  wideOnlyClass,
} from "@/lib/layout";

/** The cell of a bank figure not entered yet. */
const NO_BANK_BALANCE = (
  <span title="Enter the bank balance in House settings">—</span>
);

/** The deposit columns; a phone shows the own and gift parts under the owner instead. */
const DEPOSIT_COLUMNS: {
  label: string;
  value: (d: OwnerDepositsResponse) => number;
  className?: string;
}[] = [
  { label: "Own", value: (d) => d.own_deposits, className: wideOnlyClass },
  { label: "Gift", value: (d) => d.gift_deposits, className: wideOnlyClass },
  { label: "Share of payments", value: (d) => d.share_of_payments },
  { label: "Unspent", value: (d) => d.unspent, className: "font-medium" },
];
const PHONE_COLUMNS = DEPOSIT_COLUMNS.filter(
  (c) => c.className === wideOnlyClass,
);

function FooterRow({
  label,
  className,
  children,
}: {
  label: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <div className="flex justify-between gap-4">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className={cn("tabular-nums", className)}>{children}</dd>
    </div>
  );
}

export function SetAsideSection({
  setAside,
  owners,
  example,
}: {
  example: boolean;
  setAside: SetAsideSectionResponse;
  owners: Owner[];
}) {
  return (
    <Section
      example={example}
      id="house-set-aside"
      title="Set aside"
      description="The balance of each bucket, beside the balance last entered from the bank."
    >
      {setAside.buckets.length === 0 ? (
        <SectionEmpty>No money set aside yet.</SectionEmpty>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className={tableHeaderRowClass}>
                <th scope="col" className={headerCellClass}>
                  Bucket
                </th>
                <th scope="col" className={amountHeaderCellClass}>
                  Set aside
                </th>
              </tr>
            </thead>
            <tbody>
              {setAside.buckets.map((b) => (
                <tr
                  key={b.name}
                  className="border-b border-border-muted align-top"
                >
                  <td
                    className={cn(
                      cellClass,
                      b.is_unassigned && "text-muted-foreground",
                    )}
                  >
                    {b.name}
                    {b.is_unassigned && (
                      <span className="ml-2 text-xs">no pot tag</span>
                    )}
                  </td>
                  <td className={amountCellClass}>
                    {formatCurrency(b.balance)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <dl className="mt-3 space-y-1 text-sm">
            <FooterRow label="Total set aside">
              {formatCurrency(setAside.total)}
            </FooterRow>
            <FooterRow label="Bank balance">
              {setAside.bank_balance != null ? (
                <>
                  {formatCurrency(setAside.bank_balance)}
                  {setAside.bank_balance_as_of && (
                    <span className="ml-2 text-xs text-muted-foreground">
                      as of {formatDate(setAside.bank_balance_as_of)}
                    </span>
                  )}
                </>
              ) : (
                NO_BANK_BALANCE
              )}
            </FooterRow>
            <FooterRow
              label="Difference"
              className={
                setAside.difference != null
                  ? amountColorClass(setAside.difference)
                  : undefined
              }
            >
              {setAside.difference != null
                ? formatSignedCurrency(setAside.difference)
                : NO_BANK_BALANCE}
            </FooterRow>
          </dl>
        </div>
      )}
      {setAside.owners.length > 0 && (
        <>
          <h3
            id="house-deposits"
            className="mt-6 mb-2 text-sm font-medium text-foreground"
          >
            Deposits
          </h3>
          <div className="overflow-x-auto">
            <table aria-labelledby="house-deposits" className="w-full text-sm">
              <thead>
                <tr className={tableHeaderRowClass}>
                  <th scope="col" className={headerCellClass}>
                    Owner
                  </th>
                  {DEPOSIT_COLUMNS.map((c) => (
                    <th
                      key={c.label}
                      scope="col"
                      className={cn(amountHeaderCellClass, c.className)}
                    >
                      {c.label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {owners.map((o) => {
                  const d = forOwner(setAside.owners, o.id);
                  return (
                    d && (
                      <tr key={o.id} className="border-b border-border-muted">
                        <td className={cellClass}>
                          {o.name}
                          <p className={phoneNoteClass}>
                            {dotted(
                              ...PHONE_COLUMNS.map(
                                (c) =>
                                  `${c.label} ${formatCurrency(c.value(d))}`,
                              ),
                            )}
                          </p>
                        </td>
                        {DEPOSIT_COLUMNS.map((c) => (
                          <td
                            key={c.label}
                            className={cn(amountCellClass, c.className)}
                          >
                            {formatCurrency(c.value(d))}
                          </td>
                        ))}
                      </tr>
                    )
                  );
                })}
              </tbody>
            </table>
          </div>
        </>
      )}
    </Section>
  );
}
