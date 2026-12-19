import type { GroupOut } from "@/api/generated/model";
import { ExpandChevron } from "@/components/ExpandChevron";
import { cn } from "@/lib/cn";
import { Progress } from "./cells";
import { GroupLabel, groupColorClasses } from "./GroupLabel";

/**
 * A first-level group's header row: the fold button around its name, its count, "Now",
 * its meta and its progress. It sticks under the column header.
 */
export function GroupHeader({
  group,
  colSpan,
  folded,
  onToggle,
  controls,
}: {
  group: GroupOut;
  colSpan: number;
  folded: boolean;
  onToggle: () => void;
  /** The ids of the group's row bodies, while they show. */
  controls: string;
}) {
  return (
    <tr>
      <th
        colSpan={colSpan}
        scope="rowgroup"
        className={cn(
          "sticky top-8 z-10 border-b-2 bg-background pt-4.5 pr-1 pb-2 pl-0.5 text-left font-normal",
          groupColorClasses(group.color).border,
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

/** A second-level group's look: small capitals over its rows. */
export const SUB_GROUP_CLASS =
  "pt-2.5 pb-1 text-[11px] font-bold uppercase tracking-wider text-muted-foreground";

/** A second-level group's name: its label, then its count. */
export function SubGroupName({ group }: { group: GroupOut }) {
  return (
    <>
      {group.label}
      <span className="ml-2 font-medium tracking-normal tabular-nums">
        {group.count}
      </span>
    </>
  );
}

/** A second-level group's header row: its name over its rows, at the title's text. */
export function SubGroupHeader({
  group,
  colSpan,
  indent,
}: {
  group: GroupOut;
  colSpan: number;
  /** Where the title's text starts, in px. */
  indent: number;
}) {
  return (
    <tr>
      <th
        colSpan={colSpan}
        scope="rowgroup"
        style={{ paddingLeft: indent }}
        className={cn("text-left", SUB_GROUP_CLASS)}
      >
        <SubGroupName group={group} />
      </th>
    </tr>
  );
}
