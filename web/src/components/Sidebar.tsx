import { useCurrentNav } from "@/hooks/useCurrentNav";
import { SETTINGS_ROUTE } from "@/lib/navigation";
import { CoupleFinsLogo } from "./CoupleFinsLogo";
import { LoggedInUser } from "./LoggedInUser";
import { NavItem } from "./NavItem";
import { TierSwitch } from "./TierSwitch";

export function Sidebar() {
  const { tier, active } = useCurrentNav();
  return (
    <aside
      aria-label="Main navigation"
      className="flex w-56 shrink-0 flex-col border-r border-border bg-card"
    >
      <div className="flex items-center gap-2 px-5 py-5">
        <CoupleFinsLogo className="h-5 w-auto text-primary" />
        <span className="font-semibold text-lg text-foreground">
          CoupleFins
        </span>
      </div>

      <div className="px-3">
        <TierSwitch />
      </div>

      <nav
        aria-label="App navigation"
        className="flex flex-1 flex-col gap-1 px-3 py-4"
      >
        {tier.routes.map((route) => (
          <NavItem key={route.to} route={route} active={route.to === active} />
        ))}
        <div className="mt-auto pt-4">
          <NavItem
            route={SETTINGS_ROUTE}
            active={SETTINGS_ROUTE.to === active}
          />
        </div>
      </nav>

      <div className="border-t border-border px-4 py-4">
        <LoggedInUser compact />
      </div>
    </aside>
  );
}
