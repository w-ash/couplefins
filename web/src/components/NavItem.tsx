import { NavLink } from "react-router";
import { cn } from "@/lib/cn";
import type { NavRoute } from "@/lib/navigation";

export function NavItem({
  route: { to, label, icon: Icon },
}: {
  route: NavRoute;
}) {
  return (
    <NavLink
      to={to}
      className={({ isActive }) =>
        cn(
          "flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors duration-150",
          isActive
            ? "border-l-2 border-primary bg-accent font-medium text-accent-foreground"
            : "text-muted-foreground hover:bg-muted hover:text-foreground",
        )
      }
    >
      <Icon className="size-[18px]" />
      {label}
    </NavLink>
  );
}
