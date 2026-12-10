import { Link } from "react-router";
import type { FirstViewLine } from "@/api/generated/model";
import { formatDate } from "@/lib/format";
import { itemPath } from "@/lib/work";
import { StatePill } from "./StatePill";
import { StatusMeta } from "./StatusMeta";

/** One first-view line: the item, its state, its date and detail, and its status. */
export function WorkLine({
  line,
  whenLabel,
  detailLabel,
}: {
  line: FirstViewLine;
  whenLabel?: string;
  detailLabel?: string;
}) {
  const path = itemPath(line);
  const facts = [
    line.project_title,
    line.when && `${whenLabel ?? "By"} ${formatDate(line.when)}`,
    line.detail &&
      (detailLabel ? `${detailLabel} ${line.detail}` : line.detail),
  ].filter(Boolean);
  return (
    <li className="space-y-0.5 py-2">
      <div className="flex items-start justify-between gap-3">
        {path ? (
          <Link
            to={path}
            className="font-medium text-foreground underline-offset-2 hover:underline"
          >
            {line.title}
          </Link>
        ) : (
          <span className="font-medium text-foreground">{line.title}</span>
        )}
        <StatePill state={line.state} />
      </div>
      {facts.length > 0 && (
        <p className="text-sm text-muted-foreground">{facts.join(" · ")}</p>
      )}
      <StatusMeta status={line} flags={line.flags} />
    </li>
  );
}
