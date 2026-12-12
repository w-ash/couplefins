import { Fragment } from "react";
import { Link } from "react-router";
import { cn } from "@/lib/cn";
import { dotted } from "@/lib/format";
import { textLinkClass } from "@/lib/input-styles";
import {
  isClosed,
  STATUS_LABELS,
  type TrackerIndex,
  TYPE_LABELS,
} from "@/lib/work";
import {
  openPath,
  projectIdOf,
  type WordsLink,
  type WordsRow,
} from "@/lib/work-visuals";
import { ItemTitle } from "./ItemTitle";
import { StatePill } from "./StatePill";

/** Linked items in a sentence: each title, its project when that differs, and why a link is broken. */
function Links({
  label,
  links,
  projectId,
  index,
}: {
  label: string;
  links: WordsLink[];
  projectId: string | null;
  index: TrackerIndex;
}) {
  if (links.length === 0) return null;
  return (
    <p className="text-sm text-muted-foreground">
      {label}:{" "}
      {links.map(({ item, broken }, i) => {
        const path = openPath(index, item);
        const project = projectIdOf(index, item);
        const note = dotted(
          item.type === "project" && TYPE_LABELS.project,
          project !== projectId && project ? index.names.get(project) : null,
          isClosed(item) && STATUS_LABELS[item.status],
          broken && "broken link",
        );
        return (
          <Fragment key={item.id}>
            {i > 0 && "; "}
            {path ? (
              <Link to={path} className={textLinkClass}>
                {item.title}
              </Link>
            ) : (
              item.title
            )}
            {note && (
              <span
                className={cn(broken && "text-destructive-muted-foreground")}
              >
                {` (${note})`}
              </span>
            )}
          </Fragment>
        );
      })}
    </p>
  );
}

/** The map as a list a phone can read: each open item, what it is after, and what waits on it. */
export function MapWords({
  rows,
  index,
  projectId,
}: {
  rows: WordsRow[];
  index: TrackerIndex;
  /** The project the rows are from; null when they are all open work. */
  projectId: string | null;
}) {
  return (
    <ol aria-label="Links in words" className="divide-y divide-border-muted">
      {rows.map(({ item, after, holdsUp }) => {
        const project = projectIdOf(index, item);
        const parent = item.parent_id && index.items.get(item.parent_id);
        return (
          <li key={item.id} className="space-y-0.5 py-2.5">
            <div className="flex items-start justify-between gap-2">
              <ItemTitle path={openPath(index, item)} className="font-medium">
                {item.title}
              </ItemTitle>
              <StatePill state={item.state} />
            </div>
            <p className="text-xs text-muted-foreground">
              {dotted(
                TYPE_LABELS[item.type],
                parent &&
                  parent.type !== "project" &&
                  `Part of ${parent.title}`,
                !projectId && project && index.names.get(project),
              )}
            </p>
            <Links
              label="After"
              links={after}
              projectId={project}
              index={index}
            />
            <Links
              label="Holds up"
              links={holdsUp}
              projectId={project}
              index={index}
            />
          </li>
        );
      })}
    </ol>
  );
}
