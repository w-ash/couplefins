import type { LineGroupResponse } from "@/api/generated/model";
import { useGetCostLines } from "@/api/generated/work/work";
import { Card } from "@/components/Card";
import { Pill } from "@/components/Pill";
import { SectionHeader } from "@/components/SectionHeader";
import { cn } from "@/lib/cn";
import { formatFullDate, formatMoney } from "@/lib/format";

const NO_SNAPSHOT = "No figures from the plan model yet.";

/** The label every plan figure carries: where it comes from and how old it is. */
export function AsOf({ asOf }: { asOf: string }) {
  return (
    <p className="text-xs text-muted-foreground">
      From the plan model, as of {formatFullDate(`${asOf}T00:00:00`)}
    </p>
  );
}

const COLUMNS = [
  ["low", "Low"],
  ["high", "High"],
  ["committed", "Committed"],
  ["forecast", "Forecast"],
] as const;
type Figures = Record<(typeof COLUMNS)[number][0], string | null>;

/** Rows are grids: on a phone the label takes a line of its own above the four figures. */
const ROW =
  "grid grid-cols-4 gap-x-3 sm:grid-cols-[minmax(0,1fr)_repeat(4,6.5rem)]";
const LABEL = "col-span-4 text-left text-sm sm:col-span-1";

function FigureCells({ figures }: { figures: Figures }) {
  return COLUMNS.map(([key]) => (
    <td key={key} className="text-right text-xs tabular-nums sm:text-sm">
      {formatMoney(figures[key])}
    </td>
  ));
}

/**
 * An item's cost lines from the newest snapshot: a decision's per option, a project's
 * per item under it. A line whose item is Dropped stays, marked.
 */
export function CostLines({
  itemId,
  empty,
}: {
  itemId: string;
  empty: string;
}) {
  const { data } = useGetCostLines(itemId);
  const view = data?.status === 200 ? data.data : undefined;
  if (!view) return null;
  return (
    <Card as="section" aria-labelledby="work-costs" className="space-y-4">
      <div>
        <SectionHeader id="work-costs" title="Costs" />
        {view.as_of && <AsOf asOf={view.as_of} />}
      </div>
      {!view.as_of || view.groups.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          {view.as_of ? empty : NO_SNAPSHOT}
        </p>
      ) : (
        view.groups.map((group) => (
          <LineGroup key={group.item_id} group={group} />
        ))
      )}
    </Card>
  );
}

function LineGroup({ group }: { group: LineGroupResponse }) {
  const sums = Object.fromEntries(
    COLUMNS.map(([key]) => [
      key,
      group.lines.every((line) => line[key] === null) ? null : group[key],
    ]),
  ) as Figures;
  return (
    <table
      aria-label={`Cost lines for ${group.title}`}
      className={cn("block w-full", group.dropped && "text-muted-foreground")}
    >
      <thead className="block">
        <tr className={cn(ROW, "items-end pb-1")}>
          <th
            scope="col"
            className={cn(
              LABEL,
              "flex items-center gap-1.5 font-medium text-foreground",
            )}
          >
            {group.title}
            {group.dropped && <Pill>Dropped</Pill>}
          </th>
          {COLUMNS.map(([key, label]) => (
            <th
              key={key}
              scope="col"
              className="text-right text-xs font-normal text-muted-foreground"
            >
              {label}
            </th>
          ))}
        </tr>
      </thead>
      <tbody className="block space-y-1">
        {group.lines.map((line) => (
          <tr key={line.line_key} className={ROW}>
            <th scope="row" className={cn(LABEL, "font-normal")}>
              {line.label}
              {line.basis && (
                <span className="ml-1.5 text-xs text-muted-foreground">
                  {line.basis}
                </span>
              )}
            </th>
            <FigureCells figures={line} />
          </tr>
        ))}
      </tbody>
      {group.lines.length > 1 && (
        <tfoot className="mt-1 block border-t border-border-muted pt-1">
          <tr className={cn(ROW, "font-medium")}>
            <th scope="row" className={LABEL}>
              Sum
            </th>
            <FigureCells figures={sums} />
          </tr>
        </tfoot>
      )}
    </table>
  );
}
