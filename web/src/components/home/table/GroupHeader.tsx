import type { GroupOut } from "@/api/generated/model";
import { ExpandChevron } from "@/components/ExpandChevron";
import { cn } from "@/lib/cn";
import { Progress } from "./cells";
import { GroupLabel, groupColorClasses } from "./GroupLabel";
import { TAKING } from "./TableRow";

/**
 * A first-level group's header row: the fold button around its name, its count, "Now",
 * its meta and its progress. It sticks under the column header, over the grips of the
 * rows that scroll under it. `taking`: a drop would go in it.
 */
export function GroupHeader({
  group,
  colSpan,
  folded,
  onToggle,
  controls,
  taking,
}: {
  group: GroupOut;
  colSpan: number;
  folded: boolean;
  onToggle: () => void;
  /** The ids of the group's row bodies, while they show. */
  controls: string;
  taking: boolean;
}) {
  return (
    <tr data-group-key={group.key}>
      <th
        colSpan={colSpan}
        scope="rowgroup"
        className={cn(
          "sticky top-8 z-10 border-b-2 pt-4.5 pr-1 pb-2 pl-0.5 text-left font-normal",
          OVER_GRIPS,
          groupColorClasses(group.color).border,
          taking ? TAKING : "bg-background",
        )}
      >
        <div className="flex min-w-0 items-center gap-2.5">
          <GroupLabel
            label={group.label}
            count={group.count}
            color={group.color}
            isNow={group.is_now}
            renderName={(name) => (
              <button
                type="button"
                aria-expanded={!folded}
                aria-controls={folded ? undefined : controls}
                onClick={onToggle}
                className="flex min-w-0 items-center gap-2 rounded-md"
              >
                <ExpandChevron expanded={!folded} />
                {name}
              </button>
            )}
          />
          {group.meta && (
            <span
              title={group.meta}
              className="ml-1.5 min-w-0 shrink-[100] truncate text-sm text-muted-foreground"
            >
              {group.meta}
            </span>
          )}
          <span className="flex-1" />
          {group.progress && (
            <span className="w-50 shrink-0">
              <Progress progress={group.progress} />
            </span>
          )}
        </div>
      </th>
    </tr>
  );
}

/** Covers the pane's margin beside a stuck header, where the rows' grips show. */
export const OVER_GRIPS =
  "before:absolute before:inset-y-0 before:right-full before:w-6 before:bg-background";

/** A second-level group's look: small capitals over its rows. */
export const SUB_GROUP_CLASS =
  "pt-2.5 pb-1 text-[11px] leading-4 font-bold uppercase tracking-wider text-muted-foreground";

/** A second-level group's header row: its name over its rows, at the title's text. */
export function SubGroupHeader({
  group,
  colSpan,
  indent,
  empty,
  taking,
}: {
  group: GroupOut;
  colSpan: number;
  /** Where the title's text starts, in px. */
  indent: number;
  /** It has no rows, and shows as a place to drop one. */
  empty: boolean;
  /** A drop would go in it. */
  taking: boolean;
}) {
  return (
    <tr data-group-key={group.key} data-empty={empty || undefined}>
      <th
        colSpan={colSpan}
        scope="rowgroup"
        style={{ paddingLeft: indent }}
        className={cn("text-left", SUB_GROUP_CLASS, taking && TAKING)}
      >
        {group.label}
      </th>
    </tr>
  );
}
