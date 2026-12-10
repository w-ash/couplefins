import { History } from "lucide-react";
import type { CSSProperties } from "react";
import { Link } from "react-router";
import { cn } from "@/lib/cn";
import { formatDate, plural } from "@/lib/format";
import { DATE_KIND_LABELS, type TrackerIndex } from "@/lib/work";
import {
  type DateMove,
  dateOf,
  isClosed,
  openPath,
  projectIdOf,
  TIMELINE_DAYS,
  type Timeline,
  type TimelineRow,
} from "@/lib/work-visuals";
import { StatePill, type StateTone, stateTone } from "./StatePill";

const BAR: Record<StateTone, string> = {
  destructive: "bg-destructive",
  warning: "bg-warning",
  primary: "bg-primary",
  muted: "bg-muted-foreground/45",
};

/** Grid columns for days `from` to `to`, kept inside the six weeks. */
function columns(from: number, to: number): CSSProperties {
  const a = Math.max(0, from);
  const b = Math.min(TIMELINE_DAYS - 1, to);
  return { gridColumn: `${a + 1} / ${b + 2}` };
}

function inside(day: number): boolean {
  return day >= 0 && day < TIMELINE_DAYS;
}

/** "Finish moved from Dec 20 to Jan 3, 14 days later". */
export function moveWords(move: DateMove): string {
  const days = Math.abs(move.days);
  return `${DATE_KIND_LABELS[move.kind]} moved from ${formatDate(move.baseline)} to ${formatDate(move.now)}, ${plural("day", days)} ${move.days > 0 ? "later" : "earlier"}`;
}

function datesText(row: TimelineRow): string {
  const { item } = row;
  const finish = dateOf(item, "finish");
  if (row.milestone && finish) return `Milestone · ${formatDate(finish)}`;
  return (["start", "started", "finish", "booked"] as const)
    .map((kind) => {
      const value = dateOf(item, kind);
      return value && `${DATE_KIND_LABELS[kind]} ${formatDate(value)}`;
    })
    .filter(Boolean)
    .join(" · ");
}

/** The week lines and today's line behind every track. */
function Backdrop({ today }: { today: number }) {
  return (
    <>
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 grid grid-cols-6"
      >
        {Array.from({ length: 6 }, (_, w) => (
          <div
            // biome-ignore lint/suspicious/noArrayIndexKey: six fixed weeks
            key={w}
            className="border-l border-border-muted"
          />
        ))}
      </div>
      {inside(today) && (
        <div
          aria-hidden
          className="pointer-events-none absolute inset-y-0 w-0.5 -translate-x-1/2 bg-primary"
          style={{ left: `${((today + 0.5) / TIMELINE_DAYS) * 100}%` }}
        />
      )}
    </>
  );
}

function Track({ row, today }: { row: TimelineRow; today: number }) {
  const tone = isClosed(row.item) ? "muted" : stateTone(row.item.state);
  const point = row.milestone || row.from === row.to;
  const day = row.milestone ? row.to : row.from;
  return (
    <div className="relative">
      <Backdrop today={today} />
      <div className="relative grid grid-cols-[repeat(42,minmax(0,1fr))] grid-rows-[14px_10px] items-center py-1">
        {point ? (
          inside(day) && (
            <span
              data-mark={row.milestone ? "milestone" : "point"}
              className={cn(
                "size-2.5 rotate-45 justify-self-center rounded-[2px] ring-2 ring-card",
                BAR[tone],
              )}
              style={{ gridColumn: `${day + 1} / span 1`, gridRow: 1 }}
            />
          )
        ) : (
          <span
            data-mark="bar"
            className={cn(
              "h-2.5 rounded-full",
              row.from < 0 && "rounded-l-none",
              row.to >= TIMELINE_DAYS && "rounded-r-none",
              BAR[tone],
            )}
            style={{ ...columns(row.from, row.to), gridRow: 1 }}
          />
        )}
        {row.booked !== null && !point && inside(row.booked) && (
          <span
            aria-hidden
            className="size-1.5 justify-self-center rounded-full bg-foreground ring-2 ring-card"
            style={{ gridColumn: `${row.booked + 1} / span 1`, gridRow: 1 }}
          />
        )}
        {row.baseline &&
          (row.baseline.from === row.baseline.to ? (
            inside(row.baseline.from) && (
              <span
                data-mark="baseline"
                className="size-2 rotate-45 justify-self-center border border-dashed border-muted-foreground"
                style={{
                  gridColumn: `${row.baseline.from + 1} / span 1`,
                  gridRow: 2,
                }}
              />
            )
          ) : (
            <span
              data-mark="baseline"
              className="h-1.5 rounded-full border border-dashed border-muted-foreground"
              style={{
                ...columns(row.baseline.from, row.baseline.to),
                gridRow: 2,
              }}
            />
          ))}
      </div>
    </div>
  );
}

function WeekHeader({ timeline }: { timeline: Timeline }) {
  return (
    <div className="grid grid-cols-6 text-[11px] text-muted-foreground">
      {timeline.weeks.map((week) => (
        <span
          key={week}
          className="truncate border-l border-border-muted pl-1 tabular-nums"
        >
          {formatDate(week)}
        </span>
      ))}
    </div>
  );
}

/**
 * Six weeks of dated work, one row an item: a bar from start to finish, a diamond for a
 * milestone, and a dashed mark under it where a date moved from its baseline.
 */
export function WorkTimeline({
  timeline,
  index,
}: {
  timeline: Timeline;
  index: TrackerIndex;
}) {
  return (
    <div className="space-y-3">
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
        <li className="flex items-center gap-1.5">
          <span aria-hidden className="h-2 w-4 rounded-full bg-primary" />
          Start to finish
        </li>
        <li className="flex items-center gap-1.5">
          <span
            aria-hidden
            className="size-2 rotate-45 rounded-[2px] bg-primary"
          />
          Milestone
        </li>
        <li className="flex items-center gap-1.5">
          <span
            aria-hidden
            className="h-1.5 w-4 rounded-full border border-dashed border-muted-foreground"
          />
          Baseline: the first dates recorded
        </li>
        <li className="flex items-center gap-1.5">
          <span aria-hidden className="h-3 w-0.5 bg-primary" />
          Today
        </li>
      </ul>

      <div className="sm:grid sm:grid-cols-[14rem_1fr] lg:grid-cols-[19rem_1fr] sm:gap-x-4">
        <div className="hidden sm:block" />
        <WeekHeader timeline={timeline} />
      </div>

      {timeline.rows.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          Nothing is dated in these six weeks.
        </p>
      ) : (
        <ol aria-label="Dated work" className="divide-y divide-border-muted">
          {timeline.rows.map((row) => {
            const { item } = row;
            const projectId = projectIdOf(index, item);
            const path = openPath(index, item);
            const project = projectId ? index.names.get(projectId) : null;
            return (
              <li
                key={item.id}
                data-milestone={row.milestone ? "true" : undefined}
                className="py-2 sm:grid sm:grid-cols-[14rem_1fr] lg:grid-cols-[19rem_1fr] sm:items-center sm:gap-x-4"
              >
                <div className="min-w-0 space-y-0.5">
                  <div className="flex items-start justify-between gap-2">
                    {path ? (
                      <Link
                        to={path}
                        className="text-sm font-medium text-foreground underline-offset-2 hover:underline"
                      >
                        {item.title}
                      </Link>
                    ) : (
                      <span className="text-sm font-medium text-foreground">
                        {item.title}
                      </span>
                    )}
                    <StatePill state={item.state} />
                  </div>
                  <p className="text-xs text-muted-foreground">
                    {[project, datesText(row)].filter(Boolean).join(" · ")}
                  </p>
                  {row.moves.map((move) => (
                    <p
                      key={move.kind}
                      className="flex items-start gap-1 text-xs text-warning-muted-foreground"
                    >
                      <History
                        className="mt-px size-3.5 shrink-0"
                        aria-hidden
                      />
                      {moveWords(move)}
                    </p>
                  ))}
                </div>
                <div className="mt-1 sm:mt-0">
                  <Track row={row} today={timeline.today} />
                </div>
              </li>
            );
          })}
        </ol>
      )}

      {(timeline.undated > 0 || timeline.outside > 0) && (
        <div className="space-y-0.5 text-sm text-muted-foreground">
          {timeline.undated > 0 && (
            <p>
              {plural("open task", timeline.undated)} with no dates, not drawn.
            </p>
          )}
          {timeline.outside > 0 && (
            <p>
              {plural("open item", timeline.outside)} dated outside these six
              weeks.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
