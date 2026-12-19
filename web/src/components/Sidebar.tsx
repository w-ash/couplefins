import { useLocation } from "react-router";
import { useCurrentNav } from "@/hooks/useCurrentNav";
import { useNeedsYouCount } from "@/hooks/useHomeCounts";
import { useMediaQuery } from "@/hooks/useMediaQuery";
import { backgroundOf } from "@/hooks/useSearchParam";
import { cn } from "@/lib/cn";
import { HOME, NEEDS_YOU_ROUTE, SETTINGS_ROUTE } from "@/lib/navigation";
import { CoupleFinsLogo } from "./CoupleFinsLogo";
import { LoggedInUser } from "./LoggedInUser";
import { NavItem } from "./NavItem";
import { TierSwitch } from "./TierSwitch";

/**
 * The menu. With a record panel open under 1600 px it folds to a 60 px rail of icons,
 * at once, so the list keeps its room.
 */
export function Sidebar() {
  const { tier, active } = useCurrentNav();
  const wide = useMediaQuery("(min-width: 1600px)");
  const rail = !!backgroundOf(useLocation()) && !wide;
  const needsYou = useNeedsYouCount({ enabled: tier === HOME });
  return (
    <aside
      aria-label="Main navigation"
      className={cn(
        "flex shrink-0 flex-col border-r border-border bg-card",
        rail ? "w-15" : "w-56",
      )}
    >
      <div
        className={cn(
          "flex items-center gap-2 py-5",
          rail ? "justify-center px-0" : "px-5",
        )}
      >
        <CoupleFinsLogo className="h-5 w-auto text-primary" />
        {!rail && (
          <span className="font-semibold text-lg text-foreground">
            CoupleFins
          </span>
        )}
      </div>

      {!rail && (
        <div className="px-3">
          <TierSwitch />
        </div>
      )}

      <nav
        aria-label="App navigation"
        className={cn(
          "flex flex-1 flex-col gap-1 py-4",
          rail ? "items-center px-2.5" : "px-3",
        )}
      >
        {tier.routes.map((route) => (
          <NavItem
            key={route.to}
            route={route}
            active={route.to === active}
            rail={rail}
            count={route.to === NEEDS_YOU_ROUTE ? needsYou : undefined}
          />
        ))}
        <div className="mt-auto pt-4">
          <NavItem
            route={SETTINGS_ROUTE}
            active={SETTINGS_ROUTE.to === active}
            rail={rail}
          />
        </div>
      </nav>

      <div
        className={cn(
          "border-t border-border py-4",
          rail ? "flex justify-center px-2.5" : "px-4",
        )}
      >
        <LoggedInUser size={rail ? "rail" : "compact"} />
      </div>
    </aside>
  );
}
