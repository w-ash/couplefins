import type { ReactNode } from "react";
import type { CellOut } from "@/api/generated/model";
import { ToneBadge } from "@/components/ToneBadge";
import { cn } from "@/lib/cn";
import { INSET_FOCUS } from "@/lib/input-styles";
import { RecordLinkText } from "./RecordLinkText";
import type { RecordLink } from "./record";

/**
 * A phone row's box: 56 px, its mark, body and trail 12 px apart; its body is the whole
 * height. Brought into view, it is clear of the tabs and the toast.
 */
export const TOUCH_ROW =
  "flex min-h-14 scroll-mb-[calc(8.25rem+env(safe-area-inset-bottom))] items-center gap-3 border-b border-border-muted bg-card px-4";
/** A phone row's mark slot: 44 px, pulled 8 px into the row's padding; none without a mark. */
export const TOUCH_MARK =
  "-ml-2 flex w-11 shrink-0 justify-center empty:hidden";

/**
 * One record in a list: its mark in one column (empty when it has none, so every title
 * starts at one x), the title (a link to the record when `link` is given), meta words,
 * its status, and a trailing control. A cut title keeps its words in `title`. The
 * phone's `touch` row is 56 px: its title wraps to two lines over one muted line, the
 * meta or else the status, in the status's late tone; the two are the link, else the
 * label of a control in the mark slot (an option's radio).
 */
export function RecordRow({
  link,
  mark,
  title,
  done = false,
  bold = false,
  status,
  meta,
  trail,
  size = "default",
  rowId,
}: {
  link?: RecordLink;
  /** The mark, or a control in its place, as an option's radio. */
  mark?: ReactNode;
  title: ReactNode;
  done?: boolean;
  /** A project's title, which is bold while open. */
  bold?: boolean;
  status?: CellOut | null;
  meta?: ReactNode;
  trail?: ReactNode;
  size?: "default" | "touch";
  /** The read's id of the row. */
  rowId?: string;
}) {
  const full = typeof title === "string" ? title : undefined;
  const touch = size === "touch";
  const words = cn(
    touch ? "line-clamp-2 text-base" : "min-w-0 truncate",
    done
      ? "text-muted-foreground"
      : cn(bold ? "font-bold" : "font-medium", "text-foreground"),
  );
  const line = meta ?? status?.text;
  const body = touch ? (
    <>
      <span className={words} title={full}>
        {title}
      </span>
      {line && (
        <span
          className={cn(
            "truncate text-sm",
            status?.tone === "destructive"
              ? "text-destructive-muted-foreground"
              : "text-muted-foreground",
          )}
        >
          {line}
        </span>
      )}
    </>
  ) : (
    title
  );
  const bodyLook = touch
    ? "flex min-w-0 flex-1 flex-col self-stretch justify-center rounded-sm py-1.5"
    : words;
  const markSlot = (
    <span
      className={
        touch
          ? TOUCH_MARK
          : "inline-flex w-[22px] shrink-0 self-stretch items-center justify-center"
      }
    >
      {mark}
    </span>
  );
  // Focus comes here by script, when a row's action takes the row before it away.
  const plainBody = (
    <span
      data-row-title
      tabIndex={-1}
      className={bodyLook}
      title={touch ? undefined : full}
    >
      {body}
    </span>
  );
  return (
    <li
      data-row-id={rowId}
      className={cn(
        touch
          ? cn(TOUCH_ROW, "active:bg-muted/50")
          : cn(
              "flex min-h-9 items-center gap-2 rounded-md px-1.5 text-sm",
              link && "hover:bg-muted/50",
            ),
      )}
    >
      {touch && !link ? (
        // biome-ignore lint/a11y/noLabelWithoutControl: a control in the mark slot (an option's radio) takes a tap on the words.
        <label className="flex min-w-0 flex-1 items-center gap-3 self-stretch">
          {markSlot}
          {plainBody}
        </label>
      ) : (
        <>
          {markSlot}
          {link ? (
            <RecordLinkText
              link={link}
              plain
              title={touch ? undefined : full}
              className={cn(
                bodyLook,
                touch
                  ? INSET_FOCUS
                  : "rounded-xs decoration-input underline-offset-2 hover:underline",
              )}
            >
              {body}
            </RecordLinkText>
          ) : (
            plainBody
          )}
        </>
      )}
      {!touch && meta && (
        <span className="shrink-0 text-xs text-muted-foreground">{meta}</span>
      )}
      {/* A phone row with no trail gives its title the room. */}
      {!(touch && !trail) && (
        <span className="ml-auto flex shrink-0 items-center gap-1.5">
          {!touch && status?.text && (
            <ToneBadge tone={status.tone ?? "muted"}>{status.text}</ToneBadge>
          )}
          {trail}
        </span>
      )}
    </li>
  );
}
