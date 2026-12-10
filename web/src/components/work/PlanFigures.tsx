import type {
  AreaLineResponse,
  AreaViewResponse,
  LineGroupResponse,
} from "@/api/generated/model";
import { useGetCostLines } from "@/api/generated/work/work";
import { Card } from "@/components/Card";
import { Pill } from "@/components/Pill";
import { cn } from "@/lib/cn";
import { formatFullDate, formatMoney, plural } from "@/lib/format";

const NO_SNAPSHOT = "No figures from the plan model yet.";

/** The label every plan figure carries: where it comes from and how old it is. */
function AsOf({ asOf }: { asOf: string }) {
  return (
    <p className="text-xs text-muted-foreground">
      From the plan model, as of {formatFullDate(`${asOf}T00:00:00`)}
    </p>
  );
}

function SectionHead({ id, title }: { id: string; title: string }) {
  return (
    <h2 id={id} className="font-medium text-foreground">
      {title}
    </h2>
  );
}

/** Each area's budget, committed, forecast, and spent, from the newest snapshot. */
export function AreaFigures({ view }: { view: AreaViewResponse }) {
  return (
    <Card as="section" aria-labelledby="work-areas" className="space-y-2">
      <div>
        <SectionHead id="work-areas" title="Areas" />
        {view.as_of && <AsOf asOf={view.as_of} />}
      </div>
      {!view.as_of ? (
        <p className="text-sm text-muted-foreground">
          {NO_SNAPSHOT} They show here after its first push.
        </p>
      ) : (
        <ul className="divide-y divide-border-muted">
          {view.areas.map((area) => (
            <AreaRow key={area.area_key} area={area} />
          ))}
        </ul>
      )}
    </Card>
  );
}

function AreaRow({ area }: { area: AreaLineResponse }) {
  const figures: [string, string | null][] = [
    ["Budget", area.budget],
    ["Committed", area.committed],
    ["Forecast", area.forecast],
  ];
  if (area.spent !== null) figures.push(["Spent", area.spent]);
  return (
    <li aria-label={area.name} className="space-y-1.5 py-3">
      <div className="flex items-baseline justify-between gap-3">
        <span className="font-medium text-foreground">{area.name}</span>
        <span className="text-xs text-muted-foreground">
          {plural("open item", area.open_items)}
        </span>
      </div>
      <dl
        className={cn(
          "grid gap-x-3 gap-y-1",
          figures.length === 4 ? "grid-cols-2 sm:grid-cols-4" : "grid-cols-3",
        )}
      >
        {figures.map(([label, value]) => (
          <div key={label}>
            <dt className="text-xs text-muted-foreground">{label}</dt>
            <dd className="text-sm tabular-nums text-foreground">
              {formatMoney(value)}
            </dd>
          </div>
        ))}
      </dl>
    </li>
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
    <td key={key} className="text-right text-sm tabular-nums">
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
  showTotal = false,
}: {
  itemId: string;
  empty: string;
  showTotal?: boolean;
}) {
  const { data } = useGetCostLines(itemId);
  const view = data?.status === 200 ? data.data : undefined;
  if (!view) return null;
  return (
    <Card as="section" aria-labelledby="work-costs" className="space-y-4">
      <div>
        <SectionHead id="work-costs" title="Costs" />
        {view.as_of && <AsOf asOf={view.as_of} />}
      </div>
      {!view.as_of || view.groups.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          {view.as_of ? empty : NO_SNAPSHOT}
        </p>
      ) : (
        <>
          {view.groups.map((group) => (
            <LineGroup key={group.item_id} group={group} />
          ))}
          {showTotal && (
            <table aria-label="Total" className="block w-full">
              <tbody className="block border-t border-border pt-2">
                <tr className={cn(ROW, "font-medium")}>
                  <th scope="row" className={LABEL}>
                    Total
                  </th>
                  <FigureCells figures={view} />
                </tr>
              </tbody>
            </table>
          )}
        </>
      )}
    </Card>
  );
}

function LineGroup({ group }: { group: LineGroupResponse }) {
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
      <tfoot className="mt-1 block border-t border-border-muted pt-1">
        <tr className={cn(ROW, "font-medium")}>
          <th scope="row" className={LABEL}>
            Sum
          </th>
          <FigureCells figures={group} />
        </tr>
      </tfoot>
    </table>
  );
}
