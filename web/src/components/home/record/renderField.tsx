import type { ReactNode } from "react";
import { Link, useLocation } from "react-router";
import type { CellOut, ProgressOut } from "@/api/generated/model";
import { PersonAvatar } from "@/components/PersonAvatar";
import { ProgressBar } from "@/components/ProgressBar";
import { cn } from "@/lib/cn";
import { W } from "@/lib/home-words";
import { homeLinkClass } from "@/lib/input-styles";
import {
  isPlainClick,
  type RecordLink,
  recordPath,
  useOpenRecord,
} from "./record";

/** A cell's words on their tone: late in coral, a wait in amber. Shared with the table. */
export const CELL_TONE_TEXT = {
  destructive: "font-semibold text-destructive-muted-foreground",
  warning: "text-warning-muted-foreground",
  primary: "",
  muted: "text-muted-foreground",
} as const;

/** A progress cell: the bar, then its figures. Shared with the table. */
export function CellProgress({ progress }: { progress: ProgressOut }) {
  return (
    <span className="flex items-center gap-2">
      <span aria-hidden className="w-29">
        <ProgressBar size="sm" pct={progress.percent} />
      </span>
      <span className="text-xs tabular-nums text-muted-foreground">
        {progress.words}
      </span>
    </span>
  );
}

/** A cell's detail after its words, muted. Shared with the table. */
export function CellDetail({ detail }: { detail?: string | null }) {
  if (!detail) return null;
  return (
    <span className="text-muted-foreground">
      {W["record.detail"]}
      {detail}
    </span>
  );
}

/**
 * A link to a record inside a record: a plain click opens it in the panel (or, on a
 * page, the panel beside it); a modified click opens its page in a new tab.
 */
export function RecordLinkText({
  link,
  plain = false,
  title,
  className,
  children,
}: {
  link: RecordLink;
  /** Without the Home link's underline, as a list row's title. */
  plain?: boolean;
  /** The full words, where the link's words may be cut. */
  title?: string;
  className?: string;
  children: ReactNode;
}) {
  const open = useOpenRecord();
  const location = useLocation();
  const path = recordPath(link);
  if (!path) return <span className={className}>{children}</span>;
  return (
    <Link
      to={path}
      state={{ background: location, depth: 0 }}
      title={title}
      className={cn(!plain && homeLinkClass, className)}
      onClick={(e) => {
        if (!open || !isPlainClick(e)) return;
        e.preventDefault();
        open(link);
      }}
    >
      {children}
    </Link>
  );
}

/**
 * A record field's value: it wraps, a linked value links to its record, and an empty
 * value shows a muted dash.
 */
export function renderField(cell: CellOut): ReactNode {
  if (cell.progress) return <CellProgress progress={cell.progress} />;
  if (!cell.text) {
    return (
      <span className="text-muted-foreground">{W["record.empty_value"]}</span>
    );
  }
  const tone = cell.tone ? CELL_TONE_TEXT[cell.tone] : "";
  const words = cell.link ? (
    <RecordLinkText link={cell.link} className={tone}>
      {cell.text}
    </RecordLinkText>
  ) : (
    <span className={tone}>{cell.text}</span>
  );
  return (
    <span className="inline-flex max-w-full flex-wrap items-baseline gap-x-1.5 break-words">
      {cell.avatar && (
        <span className="self-center">
          <PersonAvatar size="xs" avatar={cell.avatar} />
        </span>
      )}
      <span title={cell.title ?? undefined} className="min-w-0">
        {words}
        <CellDetail detail={cell.detail} />
      </span>
    </span>
  );
}
