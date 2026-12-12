import { type ReactNode, useEffect, useRef } from "react";
import { Link } from "react-router";
import type { FirstViewLine } from "@/api/generated/model";
import { ToneBadge } from "@/components/ToneBadge";
import { cn } from "@/lib/cn";
import { textLinkClass } from "@/lib/input-styles";
import { itemPath } from "@/lib/work";
import { AnswerButtons, type Answered } from "./Answer";
import { type Doable, DoneButton } from "./DoneButton";
import { ItemTitle } from "./ItemTitle";
import { StaleNote } from "./StaleNote";

/**
 * One line as the server words it: the item, a state its section does not say (coral
 * only for Late), what it comes after, its ask, its flags, who set its status, Done when the
 * reader may mark it done, and Yes and No on a proposal. `title` replaces the linked
 * title; `children` follow the line.
 */
export function WorkLine({
  line,
  onDone,
  onAnswered,
  title,
  id,
  lit = false,
  children,
}: {
  line: FirstViewLine;
  onDone?: (item: Doable) => void;
  onAnswered?: (answered: Answered) => void;
  title?: ReactNode;
  id?: string;
  /** Highlighted and scrolled into view, as a row opened from a link. */
  lit?: boolean;
  children?: ReactNode;
}) {
  const after = line.after && itemPath(line.after);
  const ref = useRef<HTMLLIElement>(null);
  useEffect(() => {
    if (lit) ref.current?.scrollIntoView({ block: "center" });
  }, [lit]);
  return (
    <li
      ref={ref}
      id={id}
      className={cn(
        "space-y-2 py-2.5 transition-colors duration-300",
        lit && "rounded-sm bg-primary-muted ring-8 ring-primary-muted",
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 space-y-0.5">
          {title ?? (
            <ItemTitle path={itemPath(line)} className="font-medium">
              {line.title}
            </ItemTitle>
          )}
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
          {line.asked && (
            <p className="text-sm text-muted-foreground">{line.asked}</p>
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
      </div>
      {line.can_answer && onAnswered && (
        <AnswerButtons item={line} onAnswered={onAnswered} />
      )}
      {children}
    </li>
  );
}
