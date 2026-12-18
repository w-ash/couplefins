import { Link } from "react-router";
import { cn } from "@/lib/cn";
import type { NavRoute } from "@/lib/navigation";

/** A menu entry. `active` marks it as the entry for the current page. */
export function NavItem({
  route: { to, label, icon: Icon },
  active,
}: {
  route: NavRoute;
  active: boolean;
}) {
  return (
    <Link
      to={to}
      aria-current={active ? "page" : undefined}
      className={cn(
        "flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors duration-150",
        active
          ? "border-l-2 border-primary bg-accent font-medium text-accent-foreground"
          : "text-muted-foreground hover:bg-muted hover:text-foreground",
      )}
    >
      <Icon className="size-[18px]" />
      {label}
    </Link>
  );
}
