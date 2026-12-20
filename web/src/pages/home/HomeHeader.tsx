import type { ComponentProps, ReactNode, Ref } from "react";
import { TitleEditor } from "@/components/home/edit/Editor";
import { cn } from "@/lib/cn";
import { W } from "@/lib/home-words";

/**
 * The one Home header: a record page's crumb line, then the title row (the mark, the
 * `h1`, then what follows it: a list's view tabs, a record's actions; on the phone a
 * list's search). The title row is 36 px tall with or without what follows. On the
 * phone the title takes the row and cuts at its end. With `rename` the title is edited
 * where it stands, in the room the row has.
 */
export function HomeHeader({
  crumb,
  mark,
  title,
  titleId,
  titleRef,
  rename,
  right,
}: {
  crumb?: ReactNode;
  mark?: ReactNode;
  /** The page's title; the row holds no heading until it is known. */
  title?: ReactNode;
  titleId?: string;
  titleRef?: Ref<HTMLHeadingElement>;
  rename?: ComponentProps<typeof TitleEditor>["record"];
  right?: ReactNode;
}) {
  const look = "text-2xl font-semibold";
  const heading = (
    <h1
      id={titleId}
      ref={titleRef}
      tabIndex={-1}
      className={cn(
        "min-w-0 break-words text-foreground outline-none max-md:truncate",
        look,
      )}
    >
      {title}
    </h1>
  );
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
          <div
            className={cn(
              "flex min-w-0 items-center gap-3 max-md:flex-1",
              // Beside the actions, which go under it only where it has little room.
              rename && "flex-[1_1_20rem]",
            )}
          >
            {mark}
            {rename ? (
              <TitleEditor
                record={rename}
                className={cn("min-w-0 flex-1", look)}
              >
                {heading}
              </TitleEditor>
            ) : (
              heading
            )}
          </div>
        )}
        {right}
      </div>
    </header>
  );
}
