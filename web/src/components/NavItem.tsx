import { Link } from "react-router";
import { cn } from "@/lib/cn";
import { W } from "@/lib/home-words";
import type { NavRoute } from "@/lib/navigation";
import { Tooltip } from "./Tooltip";

/**
 * A menu entry. `active` marks it as the entry for the current page. `count` is its one
 * figure, a badge (a dot on the rail). On the rail the entry is its icon, named by a
 * tooltip.
 */
export function NavItem({
  route: { to, label, icon: Icon },
  active,
  count,
  rail = false,
}: {
  route: NavRoute;
  active: boolean;
  count?: number | null;
  rail?: boolean;
}) {
  const link = (
    <Link
      to={to}
      aria-current={active ? "page" : undefined}
      aria-label={rail && count ? W["nav.count_name"](label, count) : undefined}
      className={cn(
        "relative flex items-center gap-3 rounded-lg text-sm transition-colors duration-150",
        rail ? "size-10 justify-center" : "px-3 py-2",
        active
          ? "bg-accent font-medium text-accent-foreground shadow-[inset_2px_0_0_var(--primary)]"
          : "text-muted-foreground hover:bg-muted hover:text-foreground",
      )}
    >
      <Icon aria-hidden className="size-[18px] shrink-0" />
      {!rail && label}
      {!!count &&
        (rail ? (
          <span
            aria-hidden
            className="absolute top-1.5 right-1.5 size-2 rounded-full bg-primary ring-2 ring-card"
          />
        ) : (
          <span className="ml-auto rounded-full bg-primary-muted px-1.75 text-xs font-semibold tabular-nums text-primary-muted-foreground">
            <span className="sr-only">{W["nav.count_sep"]}</span>
            {count}
          </span>
        ))}
    </Link>
  );
  if (!rail) return link;
  return (
    <Tooltip
      side="right"
      names={!count}
      content={W["nav.rail_tip"](label, count ?? null)}
    >
      {link}
    </Tooltip>
  );
}
