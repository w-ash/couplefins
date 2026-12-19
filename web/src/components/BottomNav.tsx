import { MoreHorizontal } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { useCurrentNav } from "@/hooks/useCurrentNav";
import { useNeedsYouCount } from "@/hooks/useHomeCounts";
import { cn } from "@/lib/cn";
import { W } from "@/lib/home-words";
import { HOME, NEEDS_YOU_ROUTE, SETTINGS_ROUTE } from "@/lib/navigation";
import { MoreSheet } from "./MoreSheet";

/** The phone's tabs: the current tier's first four pages, then More for the rest. */
const TABS = 4;

const tabClass =
  "flex flex-1 flex-col items-center gap-0.5 border-t-2 pb-1.5 pt-2 text-[10px] transition-colors";

function tabTone(current: boolean): string {
  return current
    ? "border-primary font-medium text-primary"
    : "border-transparent text-muted-foreground";
}

/**
 * The phone's tabs: the tier's first four pages, then More. Needs you carries its
 * badge, the tabs' one figure, once the counts read sends it.
 */
export function BottomNav() {
  const [moreOpen, setMoreOpen] = useState(false);
  const { tier, active } = useCurrentNav();
  const needsYou = useNeedsYouCount({ enabled: tier === HOME });
  const tabs = tier.routes.slice(0, TABS);
  // Every page the menu holds that has no tab of its own lives behind More.
  const moreActive =
    active !== undefined && !tabs.some((route) => route.to === active);

  return (
    <>
      <nav
        aria-label="Mobile navigation"
        className="fixed bottom-0 left-0 right-0 z-50 border-t border-border bg-card pb-[env(safe-area-inset-bottom)] md:hidden"
      >
        <div className="flex items-stretch">
          {tabs.map(({ to, label, shortLabel, icon: Icon }) => {
            const count = to === NEEDS_YOU_ROUTE ? needsYou : null;
            return (
              <Link
                key={to}
                to={to}
                aria-current={to === active ? "page" : undefined}
                aria-label={
                  count ? W["nav.count_name"](label, count) : undefined
                }
                className={cn(tabClass, tabTone(to === active))}
              >
                <span className="relative">
                  <Icon aria-hidden className="size-5" />
                  {/* The figure is drawn, not text, so the tab's words stay its name's start. */}
                  {!!count && (
                    <span
                      aria-hidden
                      data-count={count}
                      className="absolute -top-1 left-1/2 ml-1.5 h-4 min-w-4 rounded-full bg-primary px-1 text-center text-[10px] font-semibold leading-4 tabular-nums text-primary-foreground after:content-[attr(data-count)]"
                    />
                  )}
                </span>
                {shortLabel ?? label}
              </Link>
            );
          })}
          <button
            type="button"
            onClick={() => setMoreOpen(true)}
            aria-current={moreActive ? "true" : undefined}
            className={cn(tabClass, tabTone(moreActive))}
          >
            <MoreHorizontal aria-hidden className="size-5" />
            {W["phone.more_tab"]}
          </button>
        </div>
      </nav>

      <MoreSheet
        open={moreOpen}
        onClose={() => setMoreOpen(false)}
        routes={[...tier.routes.slice(TABS), SETTINGS_ROUTE]}
      />
    </>
  );
}
