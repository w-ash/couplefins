import { useFeatures } from "@/hooks/useFeatures";
import { PRIMARY_ROUTES, visibleSecondaryRoutes } from "@/lib/navigation";
import { CoupleFinsLogo } from "./CoupleFinsLogo";
import { LoggedInUser } from "./LoggedInUser";
import { NavItem } from "./NavItem";

export function Sidebar() {
  const routes = [
    ...PRIMARY_ROUTES,
    ...visibleSecondaryRoutes(useFeatures().tracker),
  ];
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

      <nav aria-label="App navigation" className="flex-1 space-y-1 px-3 py-4">
        {routes.map((route) => (
          <NavItem key={route.to} route={route} />
        ))}
      </nav>

      <div className="border-t border-border px-4 py-4">
        <LoggedInUser compact />
      </div>
    </aside>
  );
}
