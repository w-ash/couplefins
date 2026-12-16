import { Fragment, type ReactNode, useEffect, useId, useRef } from "react";
import { Link } from "react-router";
import type {
  FirstViewLine,
  ProjectRowResponse,
  WorkItemResponse,
} from "@/api/generated/model";
import { ExpandChevron } from "@/components/ExpandChevron";
import { ToneBadge } from "@/components/ToneBadge";
import { cn } from "@/lib/cn";
import { isClosed, itemPath, itemRowId } from "@/lib/work";
import { AnswerButtons, type Answered } from "./Answer";
import { type Doable, DoneButton } from "./DoneButton";
import { HistoryList } from "./HistoryList";
import { ItemTitle } from "./ItemTitle";
import { RowAction } from "./RowAction";
import { StaleNote } from "./StaleNote";

/** The forms an opened task leads to. */
export type RowEdit = "change" | "dates" | "links";

const CLOSED_EDITS: [RowEdit, string][] = [["change", "Change"]];
const EDITS: [RowEdit, string][] = [
  ...CLOSED_EDITS,
  ["dates", "Dates"],
  ["links", "Blockers and places"],
];

/**
 * One item on its project's page: what it is, then one line on where it stands. A
 * decision links to its own page; a task opens in place to the facts its line leaves
 * out, its actions, and its history. Closed work is the quieter of the two, and offers
 * Change alone.
 */
export function ProjectRow({
  row,
  item,
  settled,
  open,
  lit,
  onToggle,
  onEdit,
  onDone,
  onAnswered,
}: {
  row: ProjectRowResponse;
  /** The item from the tracker, which its forms edit; missing until the tracker has it. */
  item: WorkItemResponse | undefined;
  /** In the settled section: a quieter row. */
  settled: boolean;
  open: boolean;
  /** Marked and scrolled into view, as a row opened from a link. */
  lit: boolean;
  onToggle: () => void;
  onEdit: (kind: RowEdit, item: WorkItemResponse) => void;
  onDone: (item: Doable) => void;
  onAnswered: (answered: Answered) => void;
}) {
  const { line } = row;
  const weight = settled ? "" : "font-medium";
  const detailsId = useId();
  const ref = useRef<HTMLLIElement>(null);
  useEffect(() => {
    if (lit) ref.current?.scrollIntoView({ block: "center" });
  }, [lit]);
  return (
    <li
      ref={ref}
      id={itemRowId(line.id)}
      className={cn(
        "space-y-4",
        settled ? "py-3" : "py-4",
        lit && "-ml-3.5 border-l-2 border-l-primary pl-3",
      )}
    >
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0 space-y-1">
          {line.type === "task" ? (
            <TaskTitle
              title={line.title}
              open={open}
              controls={detailsId}
              onToggle={onToggle}
              className={weight}
            />
          ) : (
            <ItemTitle path={itemPath(line)} className={weight}>
              {line.title}
            </ItemTitle>
          )}
          <Standing line={line} />
          <StaleNote text={line.flag} />
        </div>
        {(line.badge || line.can_mark_done) && (
          <div className="flex shrink-0 flex-col items-end gap-2">
            {line.badge && (
              <ToneBadge tone={line.late ? "destructive" : "muted"}>
                {line.badge}
              </ToneBadge>
            )}
            {line.can_mark_done && <DoneButton item={line} onDone={onDone} />}
          </div>
        )}
      </div>
      {line.can_answer && <AnswerButtons item={line} onAnswered={onAnswered} />}
      {line.type === "task" && open && (
        <div id={detailsId} className="space-y-4">
          <TaskDetails row={row} item={item} onEdit={onEdit} />
        </div>
      )}
    </li>
  );
}

/** A task's title as the button that opens it. The chevron stays with the last word. */
function TaskTitle({
  title,
  open,
  controls,
  onToggle,
  className,
}: {
  title: string;
  open: boolean;
  controls: string;
  onToggle: () => void;
  className: string;
}) {
  const last = title.lastIndexOf(" ") + 1;
  return (
    <button
      type="button"
      aria-expanded={open}
      aria-controls={open ? controls : undefined}
      onClick={onToggle}
      className={cn(
        "-my-2.5 block rounded-sm py-2.5 text-left text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
        className,
      )}
    >
      {title.slice(0, last)}
      <span className="whitespace-nowrap">
        {title.slice(last)}
        <span className="ml-1 inline-block align-text-bottom">
          <ExpandChevron expanded={open} />
        </span>
      </span>
    </button>
  );
}

/** Where the item stands, in one line: its dates, what it comes after, and its ask. */
function Standing({ line }: { line: FirstViewLine }) {
  const after = line.after && itemPath(line.after);
  const waits = after ? (
    <Link
      to={after}
      className="underline decoration-border underline-offset-2 hover:text-foreground"
    >
      {line.waits}
    </Link>
  ) : (
    line.waits
  );
  const parts: [string, ReactNode][] = [
    ["meta", line.meta],
    ["waits", waits],
    ["asked", line.asked],
  ];
  const said = parts.filter(([, part]) => part);
  if (said.length === 0) return null;
  return (
    <p className="text-sm text-muted-foreground">
      {said.map(([key, part], i) => (
        <Fragment key={key}>
          {i > 0 && " · "}
          {part}
        </Fragment>
      ))}
    </p>
  );
}

/** What an opened task adds to its line. */
function TaskDetails({
  row,
  item,
  onEdit,
}: {
  row: ProjectRowResponse;
  item: WorkItemResponse | undefined;
  onEdit: (kind: RowEdit, item: WorkItemResponse) => void;
}) {
  return (
    <>
      {row.reason && <p className="text-sm text-foreground">{row.reason}</p>}
      {row.facts.length > 0 && (
        <dl className="grid grid-cols-[5.5rem_minmax(0,1fr)] gap-x-4 gap-y-2 text-sm">
          {row.facts.map((fact) => (
            <Fragment key={fact.label}>
              <dt className="text-muted-foreground">{fact.label}</dt>
              <dd className="text-foreground">{fact.value}</dd>
            </Fragment>
          ))}
        </dl>
      )}
      {item?.notes && (
        <p className="whitespace-pre-line text-sm text-foreground">
          {item.notes}
        </p>
      )}
      <div>
        {item && (
          <div className="-ml-2 flex flex-wrap items-center gap-x-2">
            {(isClosed(item) ? CLOSED_EDITS : EDITS).map(([kind, label]) => (
              <RowAction
                key={kind}
                label={label}
                item={item.title}
                onClick={() => onEdit(kind, item)}
              />
            ))}
          </div>
        )}
        <HistoryList recordId={row.line.id} label="History" />
      </div>
    </>
  );
}
