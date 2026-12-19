import type { ReactNode } from "react";
import type { CellOut } from "@/api/generated/model";
import { ToneBadge } from "@/components/ToneBadge";
import { cn } from "@/lib/cn";
import { RecordLinkText } from "./RecordLinkText";
import type { RecordLink } from "./record";

/**
 * One record in a list: its mark in one 22 px column (empty when it has none, so every
 * title starts at one x), the title (a link to the record when `link` is given), meta
 * words, its status, and a trailing control. A cut title keeps its words in `title`.
 */
export function RecordRow({
  link,
  mark,
  title,
  done = false,
  status,
  meta,
  trail,
  className,
}: {
  link?: RecordLink;
  /** The mark, or a control in its place, as an option's radio. */
  mark?: ReactNode;
  title: ReactNode;
  done?: boolean;
  status?: CellOut | null;
  meta?: ReactNode;
  trail?: ReactNode;
  className?: string;
}) {
  const full = typeof title === "string" ? title : undefined;
  const words = cn(
    "min-w-0 truncate",
    done ? "text-muted-foreground" : "font-medium text-foreground",
  );
  return (
    <li
      className={cn(
        "flex min-h-9 items-center gap-2 rounded-md px-1.5 text-sm",
        link && "hover:bg-muted/50",
        className,
      )}
    >
      <span className="inline-flex w-[22px] shrink-0 justify-center">
        {mark}
      </span>
      {link ? (
        <RecordLinkText
          link={link}
          plain
          title={full}
          className={cn(
            words,
            "rounded-xs decoration-input underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring",
          )}
        >
          {title}
        </RecordLinkText>
      ) : (
        <span className={words} title={full}>
          {title}
        </span>
      )}
      {meta && (
        <span className="shrink-0 text-xs text-muted-foreground">{meta}</span>
      )}
      <span className="ml-auto flex shrink-0 items-center gap-1.5">
        {status?.text && (
          <ToneBadge tone={status.tone ?? "muted"}>{status.text}</ToneBadge>
        )}
        {trail}
      </span>
    </li>
  );
}
