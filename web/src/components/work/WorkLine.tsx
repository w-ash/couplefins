import { Link } from "react-router";
import type { FirstViewLine } from "@/api/generated/model";
import { ToneBadge } from "@/components/ToneBadge";
import { textLinkClass } from "@/lib/input-styles";
import { itemPath } from "@/lib/work";
import { type Doable, DoneButton } from "./DoneButton";
import { ItemTitle } from "./ItemTitle";
import { StaleNote } from "./StaleNote";

/**
 * One first-view line as the server words it: the item, a state its section does not
 * say (coral only for Late), what it waits on, its flags, who set its status, and Done
 * when the reader may mark it done.
 */
export function WorkLine({
  line,
  onDone,
}: {
  line: FirstViewLine;
  onDone?: (item: Doable) => void;
}) {
  const after = line.after && itemPath(line.after);
  return (
    <li className="flex items-start justify-between gap-3 py-2.5">
      <div className="min-w-0 space-y-0.5">
        <ItemTitle path={itemPath(line)} className="font-medium">
          {line.title}
        </ItemTitle>
        {line.meta && (
          <p className="text-sm text-muted-foreground">{line.meta}</p>
        )}
        {line.waits && (
          <p className="text-sm text-muted-foreground">
            {after ? (
              <Link to={after} className={textLinkClass}>
                {line.waits}
              </Link>
            ) : (
              line.waits
            )}
          </p>
        )}
        <StaleNote text={line.flag} />
        {line.status_note && (
          <p className="text-xs text-muted-foreground">{line.status_note}</p>
        )}
      </div>
      <div className="flex shrink-0 flex-col items-end gap-2">
        {line.badge && (
          <ToneBadge tone={line.late ? "destructive" : "muted"}>
            {line.badge}
          </ToneBadge>
        )}
        {line.can_mark_done && <DoneButton item={line} onDone={onDone} />}
      </div>
    </li>
  );
}
