import type { ReactNode, Ref } from "react";
import { W } from "@/lib/home-words";

/**
 * The one Home header: a record page's crumb line, then the title row (the mark, the
 * `h1`, then what follows it: a list's view tabs, a record's actions; on the phone a
 * list's search). The title row is 36 px tall with or without what follows. On the
 * phone the title takes the row and cuts at its end.
 */
export function HomeHeader({
  crumb,
  mark,
  title,
  titleId,
  titleRef,
  right,
}: {
  crumb?: ReactNode;
  mark?: ReactNode;
  /** The page's title; the row holds no heading until it is known. */
  title?: ReactNode;
  titleId?: string;
  titleRef?: Ref<HTMLHeadingElement>;
  right?: ReactNode;
}) {
  return (
    <header className="px-4 pt-4 pb-2 md:px-6 md:pt-3.5 md:pb-2.5">
      {crumb !== undefined && (
        <nav
          aria-label={W["shell.crumb_name"]}
          className="mb-0.5 h-4 text-xs leading-4 text-muted-foreground"
        >
          {crumb}
        </nav>
      )}
      <div className="flex min-h-9 flex-wrap items-center gap-x-4 gap-y-2">
        {title !== undefined && (
          <div className="flex min-w-0 items-center gap-3 max-md:flex-1">
            {mark}
            <h1
              id={titleId}
              ref={titleRef}
              tabIndex={-1}
              className="min-w-0 text-2xl font-semibold break-words text-foreground outline-none max-md:truncate"
            >
              {title}
            </h1>
          </div>
        )}
        {right}
      </div>
    </header>
  );
}
